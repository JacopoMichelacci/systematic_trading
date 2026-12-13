"""Risk-first trader for butter_chicken_pasta (weeks 5–7).

What the live blocks grade, and where it is handled:

  act on the flashes (wk 7)    one 1-share limit order on the flashed symbol,
                               sent from inside the FLASH event handler (no
                               wait for the next tick), priced at the far end
                               of the jump: accepted at once, filled only at
                               a ~2% better price          -> _flash_signal()
  quota rejections < 5%        one message per flash and per seat, nothing
                               else on an expensive venue; never a cancel, so
                               the cancellation-fee bill is $0
  O(1) hot path                on_tick / on_event do constant work: no scan
                               of the price history, no sorting
  no forced liquidation        cash-funded 1-share orders under per-session
                               budgets; never short, never margin, never
                               futures                      -> _check_buy()
  position <= scenario limit   hard caps in code, at SEAT and at TEAM scope
                               (the venue enforces the limit per team)
  survive a halt, then resume  no orders to a halted symbol -> halted
  a bid in the IPO bookbuild   on_ipo(): top of the range, small size
  connected >= 80%             nothing here may raise into the SDK's listen
                               loop (that drops the socket); run the seats
                               under `python -m team.run_block`

"Do the arithmetic before every trade": the liquidity-TAKING strategies (seed
basket, earnings buys, heartbeat, resume buys) run only on a venue whose
published taker fee is at most MAX_TAKER_FEE. On the house venue at 200 bp
they are off and the bot only answers flashes, passively.

Run one seat:   TEAM_ID=butter_chicken_pasta_trader_1 python -m team.trader
Run them all:   python -m team.run_block
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import pathlib
import time

# `arena` must be imported first: it puts engine/ on sys.path, which is where
# the `trader` package below lives.
from arena import Signal, Trader  # isort: skip
from arena.trader import _AdaptedTraderBot  # isort: skip
from shared.messages import IPOSubscribe, PlaceOrder  # isort: skip
import trader.config as _engine_config  # isort: skip
from trader.trader import MarketData, Portfolio  # isort: skip

from team.config import BROKER_IDS, TRADER_IDS
from team.finale import DESK_EVENTS, NEWS_EVENTS, FinaleMarket, FinaleStrategy
from team.risk_guard import GuardLimits, RiskGuard
from team.week08 import FOLLOWERS, ORDER_AGE, QUOTE_AGE, LinkRouter, to_signal

logger = logging.getLogger("team.trader")
decision_log = logging.getLogger("team.decisions")
decision_log.setLevel(logging.WARNING)
decision_log.propagate = False

# ── universe ────────────────────────────────────────────────────────────
# The ten cash equities, and nothing else: no index future (margin, daily
# settlement), no freshly listed IPO names (thin books).
TRADABLE = ("MSFT", "INTC", "AAPL", "NVDA", "TSLA",
            "AMZN", "GOOGL", "META", "NFLX", "AMD")
QUANTITY = 1
TEAM_BOT_IDS = frozenset(BROKER_IDS) | frozenset(TRADER_IDS)

# ── hard risk limits ────────────────────────────────────────────────────
# Used until the scenario tells us its position limit (WEEK_CHANGED, or the
# SESSION_OPEN we get when joining mid-session). Deliberately low.
DEFAULT_POSITION_LIMIT = 400
# One seat never holds more than min(SEAT_HARD_CAP, limit // 5) of a symbol,
# and the whole team (4 bots) never more than limit // 2: the venue checks
# the limit at TEAM scope, so we stay at half of it.
SEAT_HARD_CAP = 100
# Per process and per session: shares added per symbol, orders, and dollars.
SESSION_SHARES_PER_SYMBOL = 10
MAX_ORDERS_PER_SESSION = 80
MAX_SESSION_NOTIONAL = 25_000.0     # ~10% of a $250k seat
# Cash needed on top of the order's cost (venue fees, a stale ask).
BUY_CASH_BUFFER = 1.01
# The venue rejects limit prices more than 10% from its mark (PRICE_BAND).
# Never lift an ask further than this above the book mid.
MAX_ASK_OVER_MID = 1.05

# ── IPO ─────────────────────────────────────────────────────────────────
IPO_SHARES = 100                    # per seat; three seats bid
IPO_MAX_NOTIONAL = 10_000.0

# ── timing, in on_tick calls (~0.5 s each) ──────────────────────────────
# Counted on our own tick counter, never on len(market.prices()): that
# history is a deque capped at 200 and stops growing (live bug, week 4).
CONNECT_SETTLE_TICKS = 6            # let the books and leaderboard arrive
POST_CROSS_WAIT_TICKS = 10          # let the brokers rebuild after the cross
PREOPEN_MAX_TICKS = 240             # backstop if AUCTION_RESULT is missed
SEED_SPACING_TICKS = 4              # one seed order every ~2 s
SEED_MAX_TICKS = 1200               # give up on unbuyable seeds after 10 min
HEARTBEAT_TICKS = 240               # an order at least every ~2 min
RESUME_SETTLE_TICKS = 6             # after a resume, let quotes come back
RESUME_FALLBACK_TICKS = 60          # then trade another symbol instead
MAX_EVENT_WAIT_TICKS = 600          # drop an unfillable earnings event

# ── fees ────────────────────────────────────────────────────────────────
# Liquidity-taking strategies run only where the venue's published taker fee
# is at most this (a fraction of notional). Unknown fee = do not take.
MAX_TAKER_FEE = 0.005
DEFAULT_TAKER_FEE: float | None = None
# ...and only when asked for: BCP_TAKING=1 in the environment. Off by default
# since the seats also run on the cheap team venues (8–14 bp), where the fee
# rule alone would switch the seed basket and heartbeat on.
TAKING_ENABLED = os.environ.get("BCP_TAKING", "").lower() in (
    "1", "true", "on", "yes")

# ── flashes (week 7) ────────────────────────────────────────────────────
# A flash: one symbol jumps pct (1.5–2.5%) and walks back within ~2 ticks.
# Graded: an order on that symbol within 5 s of the FLASH event.
FLASH_MAX_AGE_SEC = 4.0             # older than this: too late, send nothing
MAX_FLASH_ORDERS = 60               # per session (15–20 flashes expected)
FLASH_MAX_PCT = 0.03                # never price further than this from fair
FLASH_KEEP_SHARES = 5               # a flash sell never takes us below this

# ── halts, in seconds ───────────────────────────────────────────────────
DEFAULT_HALT_SEC = 300.0            # the venue's per-symbol halt
HALT_GRACE_SEC = 20.0               # only if TRADING_RESUMED never arrives


def _flag(name: str) -> bool:
    return os.getenv(name, "").lower() in ("1", "true", "on", "yes")


def _valid_price(price) -> bool:
    """Reject missing, boolean, non-finite or non-positive prices."""
    return (isinstance(price, (int, float)) and not isinstance(price, bool)
            and math.isfinite(price) and price > 0)


class MyTrader(Trader):
    """One share at a time. Taker orders are BUY-only via _check_buy();
    the only sells are passive flash orders out of shares already held."""

    def __init__(self) -> None:
        self.team_id: str = os.environ.get("TEAM_ID", "")
        self.tick_count: int = 0
        self.exchange_tick: int | None = None
        self._now = time.monotonic          # injectable clock (tests)
        self.finale_mode = os.getenv("BCP_FINALE", "")
        self.finale = (FinaleStrategy(
            frozenset(TRADABLE),
            session_caps=_flag("BCP_SESSION_CAPS"),
            tell_model=_flag("BCP_TELL_MODEL"),
        ) if self.finale_mode == "active" else None)
        self.finale_stop = pathlib.Path(__file__).resolve().parents[1] / "logs" / "FINALE.STOP"

        # The kill switch: consulted before any signal logic, on every path.
        self.guard = RiskGuard(GuardLimits.from_env())

        # Scenario (from WEEK_CHANGED / the mid-session SESSION_OPEN).
        self.position_limit: int | None = None
        self.week = None
        self.week08_orders = []
        self.week08_ssr = set()
        router_dir = os.environ.get("BCP_WEEK08_ROUTER")
        venue = os.environ.get("BCP_VENUE") or "house"
        self.link_router = LinkRouter(router_dir, venue) if router_dir else None

        # Connection / session phase.
        self.connect_tick: int = 0
        self.active_tick: int | None = None
        self.in_preopen: bool = False
        self.preopen_tick: int | None = None
        self.in_preclose: bool = False
        self.liquidated: bool = False
        self.risk_off: bool = False
        # The venue's taker fee (FEE_SCHEDULE, sent at every connect).
        self.taker_fee: float | None = DEFAULT_TAKER_FEE

        # Halts: symbol -> local time after which we stop believing it.
        self.halted: dict[str, float] = {}
        self.market_halt_until: float | None = None

        self._reset_session()

    def _reset_session(self) -> None:
        """Everything that belongs to one trading session."""
        self.bought: dict[str, int] = {}
        self.orders_sent: int = 0
        self.spent: float = 0.0
        self.last_order_tick: int = self.tick_count
        self.rotation: int = 0
        self.seed_queue: list[str] = list(TRADABLE)
        self.seed_start_tick: int | None = None
        self.last_seed_tick: int = -10**9
        self.resume_queue: list[dict] = []
        self.pending_events: list[dict] = []
        self.seen_events: set[tuple] = set()
        self.pending_flash: dict | None = None
        self.flashes_seen: int = 0
        self.flash_orders: int = 0
        self.resting_sells: dict[str, int] = {}
        self._flash_made: Signal | None = None

    # ── the one gate every order goes through ───────────────────────────

    def _caps(self) -> tuple[int, int]:
        """(seat cap, team cap) in shares per symbol."""
        limit = self.position_limit or DEFAULT_POSITION_LIMIT
        return min(SEAT_HARD_CAP, limit // 5), limit // 2

    def _check_buy(self, market, portfolio, symbol: str
                   ) -> tuple[Signal | None, str]:
        """A 1-share marketable limit BUY, or None and the reason why not."""
        if symbol not in TRADABLE:
            return None, "not in the tradable universe"
        if symbol in self.halted:
            return None, "halted"

        ask = market.best_ask(symbol)
        if not _valid_price(ask):
            return None, "no ask in the book"
        mid = market.mid_price(symbol)
        if _valid_price(mid) and ask > mid * MAX_ASK_OVER_MID:
            return None, "ask too far above the mid"

        positions = portfolio.positions
        own = int(positions.get(symbol, 0))
        seat_cap, team_cap = self._caps()
        if own + QUANTITY > seat_cap:
            return None, f"seat cap ({own} held, cap {seat_cap})"
        teammates = getattr(portfolio, "teammates", None)
        if isinstance(teammates, dict):
            team = own + int(teammates.get(symbol, 0))
        else:                       # unknown: assume every seat holds as much
            team = own * max(1, len(TEAM_BOT_IDS))
        if team + QUANTITY > team_cap:
            return None, f"team cap ({team} held, cap {team_cap})"

        if self.bought.get(symbol, 0) + QUANTITY > SESSION_SHARES_PER_SYMBOL:
            return None, "session share budget for this symbol"
        if self.orders_sent >= MAX_ORDERS_PER_SESSION:
            return None, "session order budget"
        cost = ask * QUANTITY
        if self.spent + cost > MAX_SESSION_NOTIONAL:
            return None, "session notional budget"

        cash = portfolio.cash
        if (not isinstance(cash, (int, float)) or not math.isfinite(cash)
                or cash < cost * BUY_CASH_BUFFER):
            return None, "not enough cash"
        if not portfolio.can_buy(symbol, QUANTITY, ask):
            return None, "not enough cash (SDK check)"
        return Signal(symbol=symbol, side="buy", quantity=QUANTITY,
                      price=ask), "ok"

    def _any_buy(self, market, portfolio) -> Signal | None:
        """The next buyable symbol in rotation, if there is one."""
        n = len(TRADABLE)
        for i in range(n):
            symbol = TRADABLE[(self.rotation + i) % n]
            signal, _ = self._check_buy(market, portfolio, symbol)
            if signal is not None:
                self.rotation = (self.rotation + i + 1) % n
                return signal
        return None

    def _record(self, signal: Signal) -> None:
        """Charge an order we are about to send against the budgets."""
        self.bought[signal.symbol] = (
            self.bought.get(signal.symbol, 0) + signal.quantity)
        self.orders_sent += 1
        self.spent += signal.price * signal.quantity
        self.last_order_tick = self.tick_count

    # ── halts ───────────────────────────────────────────────────────────

    def _queue_resume(self, symbol: str, why: str) -> None:
        if symbol in TRADABLE:
            self.resume_queue = [r for r in self.resume_queue
                                 if r["symbol"] != symbol]
            self.resume_queue.append({"symbol": symbol,
                                      "tick": self.tick_count})
        else:                       # not ours to trade: resume elsewhere
            self.last_order_tick = -10**9
        logger.info("RESUMED: %s (%s) — activity resumes", symbol, why)

    def _expire_halts(self) -> None:
        """Fallback for a TRADING_RESUMED we never received."""
        now = self._now()
        for symbol, until in list(self.halted.items()):
            if now >= until:
                del self.halted[symbol]
                self._queue_resume(symbol, "halt timed out locally")
        if self.market_halt_until is not None and now >= self.market_halt_until:
            self.market_halt_until = None
            self.last_order_tick = -10**9
            logger.info("RESUMED: market-wide halt timed out locally")

    # ── strategies, highest priority first ──────────────────────────────

    def _resume_step(self, market, portfolio) -> Signal | None:
        """Trade a symbol again as soon as its halt is lifted."""
        while self.resume_queue:
            item = self.resume_queue[0]
            symbol = item["symbol"]
            age = self.tick_count - item["tick"]
            if symbol in self.halted:               # halted again
                self.resume_queue.pop(0)
                continue
            if age < RESUME_SETTLE_TICKS:
                return None
            signal, why = self._check_buy(market, portfolio, symbol)
            if signal is not None:
                self.resume_queue.pop(0)
                logger.info("RESUME BUY %d %s @ %.2f", signal.quantity,
                            symbol, signal.price)
                return signal
            if age < RESUME_FALLBACK_TICKS:
                return None
            self.resume_queue.pop(0)
            logger.info("Resume: %s not buyable (%s) — trading another "
                        "symbol instead", symbol, why)
            signal = self._any_buy(market, portfolio)
            if signal is not None:
                logger.info("RESUME BUY (fallback) %d %s @ %.2f",
                            signal.quantity, signal.symbol, signal.price)
                return signal
            self.last_order_tick = -10**9           # heartbeat asap
        return None

    def _earnings_step(self, market, portfolio) -> Signal | None:
        """Buy one share on a positive earnings print; skip negative ones."""
        for event in list(self.pending_events):
            symbol, pct = event["symbol"], event["pct"]
            if self.tick_count - event["tick"] > MAX_EVENT_WAIT_TICKS:
                self.pending_events.remove(event)
                logger.info("EVENT EXPIRED: %s (last blocker: %s)",
                            symbol, event.get("why", "n/a"))
                continue
            if (not isinstance(pct, (int, float)) or isinstance(pct, bool)
                    or not math.isfinite(pct) or pct <= 0):
                self.pending_events.remove(event)
                logger.info("EVENT SKIPPED: %s pct=%s — long-only, no buy "
                            "into a negative or unknown print", symbol, pct)
                continue
            signal, why = self._check_buy(market, portfolio, symbol)
            if signal is not None:
                self.pending_events.remove(event)
                logger.info("EVENT BUY %d %s @ %.2f (pct=%+.3f)",
                            signal.quantity, symbol, signal.price, pct)
                return signal
            event["why"] = why
        return None

    def _seed_step(self, market, portfolio) -> Signal | None:
        """One share of every equity after the cross, a few seconds apart."""
        if not self.seed_queue:
            return None
        if self.seed_start_tick is None:
            self.seed_start_tick = self.tick_count
        if self.tick_count - self.seed_start_tick > SEED_MAX_TICKS:
            logger.info("Seed basket: giving up on %s", self.seed_queue)
            self.seed_queue.clear()
            return None
        if self.tick_count - self.last_seed_tick < SEED_SPACING_TICKS:
            return None
        for symbol in list(self.seed_queue):
            signal, _ = self._check_buy(market, portfolio, symbol)
            if signal is not None:
                self.seed_queue.remove(symbol)
                self.last_seed_tick = self.tick_count
                logger.info("SEED BUY %d %s @ %.2f (%d left)",
                            signal.quantity, symbol, signal.price,
                            len(self.seed_queue))
                return signal
        return None

    def _heartbeat_step(self, market, portfolio) -> Signal | None:
        """Keep trading through the block: an order every couple of minutes."""
        if self.tick_count - self.last_order_tick < HEARTBEAT_TICKS:
            return None
        signal = self._any_buy(market, portfolio)
        if signal is not None:
            logger.info("HEARTBEAT BUY %d %s @ %.2f", signal.quantity,
                        signal.symbol, signal.price)
        return signal

    # ── flashes ─────────────────────────────────────────────────────────

    def _room_to_buy(self, portfolio, symbol: str) -> bool:
        """Seat and team caps for one more share (unknown book: allowed —
        one resting share cannot breach a limit the venue also enforces)."""
        if not getattr(portfolio, "synced", True):
            return True
        own = int(portfolio.positions.get(symbol, 0))
        seat_cap, team_cap = self._caps()
        teammates = getattr(portfolio, "teammates", None)
        team = own + (int(teammates.get(symbol, 0))
                      if isinstance(teammates, dict)
                      else own * (len(TEAM_BOT_IDS) - 1))
        cash = portfolio.cash
        return (own + QUANTITY <= seat_cap and team + QUANTITY <= team_cap
                and isinstance(cash, (int, float)) and math.isfinite(cash))

    def _flash_signal(self, market, portfolio) -> Signal | None:
        """The order that answers the pending flash, or None. O(1).

        The limit sits at the far end of the jump, start × (1 ± |pct|):
          flash up, and we hold the shares  -> SELL at the top
          otherwise                         -> BUY at the bottom
        The venue accepts it at once (that is what is graded). It fills only
        if the price actually gets there, ~2% better than fair value, and the
        price is walking back within two ticks. If it does not fill it rests
        and costs nothing: we never cancel, so there is no cancellation fee.
        """
        flash, self.pending_flash = self.pending_flash, None
        if flash is None:
            return None
        symbol, pct = flash["symbol"], flash["pct"]
        age = self._now() - flash["at"]
        blocker = None
        if age > FLASH_MAX_AGE_SEC:
            blocker = f"{age:.1f}s old — too late"
        elif self.liquidated or self.risk_off:
            blocker = "risk stop"
        elif self.in_preopen or self.in_preclose:
            blocker = "auction"
        elif self.market_halt_until is not None or symbol in self.halted:
            blocker = "halted"
        elif self.flash_orders >= MAX_FLASH_ORDERS:
            blocker = "flash order budget"
        if blocker:
            logger.info("FLASH %s not answered: %s", symbol, blocker)
            return None

        ref = flash["start"]
        if not _valid_price(ref):
            ref = market.mid_price(symbol)
        if not _valid_price(ref):
            ref = market.best_bid(symbol) or market.best_ask(symbol)
        if not _valid_price(ref):
            logger.info("FLASH %s not answered: no reference price", symbol)
            return None
        size = min(abs(pct), FLASH_MAX_PCT)

        synced = getattr(portfolio, "synced", True)
        own = int(portfolio.positions.get(symbol, 0)) if synced else 0
        spare = own - self.resting_sells.get(symbol, 0) - FLASH_KEEP_SHARES
        can_sell = synced and spare >= QUANTITY
        can_buy = self._room_to_buy(portfolio, symbol) and (
            not synced or portfolio.cash >= ref * QUANTITY * BUY_CASH_BUFFER)

        if (pct > 0 and can_sell) or (not can_buy and can_sell):
            side = "sell"
            price = math.ceil(ref * (1 + size) * 100) / 100
        elif can_buy:
            side = "buy"
            price = math.floor(ref * (1 - size) * 100) / 100
        else:
            logger.info("FLASH %s not answered: no room to buy or sell", symbol)
            return None
        if not _valid_price(price):
            return None

        signal = Signal(symbol=symbol, side=side, quantity=QUANTITY, price=price)
        self.flash_orders += 1
        self.last_order_tick = self.tick_count
        if side == "sell":
            self.resting_sells[symbol] = self.resting_sells.get(symbol, 0) + 1
        self._flash_made = signal
        logger.info("FLASH ORDER %s %d %s @ %.2f (flash %+.2f%% from %.2f, "
                    "%.0f ms after the event)", side.upper(), QUANTITY, symbol,
                    price, pct * 100, ref, age * 1000)
        return signal

    def take_flash(self, market, portfolio) -> Signal | None:
        """Called by _SeatBot the moment a FLASH event arrives. Never raises."""
        try:
            if self.guard.tripped:
                return None
            signal = self._flash_signal(market, portfolio)
            if signal is not None and not self.guard.allows(signal, market, portfolio):
                logger.warning("RISK GUARD blocked the flash order on %s", signal.symbol)
                return None
            return signal
        except Exception:
            logger.exception("flash reaction failed — ignored")
            return None

    # ── hooks ───────────────────────────────────────────────────────────

    def _decide(self, market, portfolio) -> Signal | None:
        self._expire_halts()

        # A flash not yet answered from the event handler: answer it now.
        if self.pending_flash is not None:
            signal = self._flash_signal(market, portfolio)
            if signal is not None:
                return signal

        # Hard stops.
        if self.liquidated or self.risk_off:
            return None
        if not getattr(portfolio, "synced", True):
            return None             # positions unknown: the caps mean nothing
        if self.in_preopen:
            if self.preopen_tick is None:
                self.preopen_tick = self.tick_count
            if self.tick_count - self.preopen_tick <= PREOPEN_MAX_TICKS:
                return None
            logger.warning("Still pre-open after %d ticks — assuming the "
                           "cross happened and resuming", PREOPEN_MAX_TICKS)
            self.in_preopen = False
        if self.in_preclose:
            return None             # closing auction: send nothing
        if self.market_halt_until is not None:
            return None
        if self.tick_count - self.connect_tick < CONNECT_SETTLE_TICKS:
            return None
        if self.active_tick is None:
            self.active_tick = self.tick_count
        if self.tick_count - self.active_tick < POST_CROSS_WAIT_TICKS:
            return None

        # Liquidity-taking strategies: only where taking is cheap enough.
        if (not TAKING_ENABLED or self.taker_fee is None
                or self.taker_fee > MAX_TAKER_FEE):
            return None
        for step in (self._resume_step, self._earnings_step, self._seed_step,
                     self._heartbeat_step):
            signal = step(market, portfolio)
            if signal is not None:
                return signal
        return None

    def _week08_quote(self, market, portfolio, symbol, now):
        if symbol in self.halted or now - market.updated.get(symbol, -math.inf) > QUOTE_AGE:
            return {}
        own = portfolio.positions.get(symbol, 0)
        team = own + (portfolio.teammates or {}).get(symbol, 0)
        mark = market.marks.get(symbol)
        seat_cap, team_cap = self._caps()
        fee = self.taker_fee
        if fee is None or self.orders_sent >= MAX_ORDERS_PER_SESSION:
            return {}
        quotes = {}
        for side, price, delta in (
            ("buy", market.best_ask(symbol), QUANTITY),
            ("sell", market.best_bid(symbol), -QUANTITY),
        ):
            if (not _valid_price(price) or abs(own + delta) > seat_cap
                    or abs(team + delta) > team_cap
                    or self.spent + price * QUANTITY > MAX_SESSION_NOTIONAL):
                continue
            if _valid_price(mark) and abs(price / mark - 1) > 0.075:
                continue
            if side == "buy" and portfolio.cash < price * QUANTITY * (1 + fee):
                continue
            if side == "sell" and own < QUANTITY and symbol in self.week08_ssr:
                continue
            quotes[side] = price
        return quotes

    def _week08_signal(self, market, portfolio):
        router = self.link_router
        if router is None:
            return None
        self._expire_halts()
        if (self.liquidated or self.risk_off or not portfolio.synced
                or self.in_preopen or self.in_preclose or self.market_halt_until is not None):
            router.clear()
            self.week08_orders.clear()
            return None
        now = self._now()
        quotes = {symbol: self._week08_quote(market, portfolio, symbol, now)
                  for symbol in FOLLOWERS}
        self.week08_orders.extend(router.step(now, quotes, self.taker_fee))
        while self.week08_orders:
            symbol, side, price, leader, lag, change, trigger = self.week08_orders.pop(0)
            if now - trigger >= ORDER_AGE or now < router.suppress_until:
                continue
            touch = quotes[symbol].get(side)
            if touch is None or (side == "buy" and touch > price) or (side == "sell" and touch < price):
                continue
            signal = to_signal(symbol, side, price)
            self._record(signal)
            logger.info("LINK ORDER %s %s %s @ %.4f leader=%s move=%+.6f lag=%d delay_ms=%.0f",
                        router.venue, side.upper(), symbol, price, leader, change, lag,
                        (now - trigger) * 1000)
            return signal
        return None

    def _trace(self, kind, market, portfolio, **fields):
        if not decision_log.isEnabledFor(logging.INFO):
            return
        decision_log.info("%s", json.dumps({
            "time": time.time(),
            "team_id": self.team_id,
            "venue": os.getenv("BCP_VENUE") or "house",
            "event": kind,
            "tick": self.tick_count,
            "last_exchange_tick": self.exchange_tick,
            "week": self.week,
            "cash": portfolio.cash,
            "positions": portfolio.positions,
            "net_worth": portfolio.net_worth(market),
            "realized_pnl": portfolio.realized_pnl,
            "unrealized_pnl": portfolio.unrealized_pnl(market),
            "fees_paid": portfolio.total_fees_paid,
            "risk": {
                "synced": getattr(portfolio, "synced", True),
                "risk_off": self.risk_off,
                "kill_switch": self.guard.tripped,
                "liquidated": self.liquidated,
                "market_halt": self.market_halt_until is not None,
                "halted_symbols": sorted(self.halted),
                "ssr": sorted(self.week08_ssr),
                "auction": self.in_preopen or self.in_preclose,
                "taker_fee": self.taker_fee,
                "position_cap": self._caps()[0],
            },
            **fields,
        }, separators=(",", ":")))

    def on_tick(self, market, portfolio) -> Signal | None:
        """The kill switch first, then the strategy, then the risk limits."""
        try:
            may_send = not (self.in_preopen or self.in_preclose
                            or self.market_halt_until is not None
                            or (self.guard.tripped and self.finale_stop.exists()))
            stopped, signal = self.guard.step(market, portfolio, self.halted, may_send)
            if stopped:
                self._expire_halts()
            else:
                signal = self._select_signal(market, portfolio)
                if signal is not None and not self.guard.allows(signal, market, portfolio):
                    logger.warning("RISK GUARD blocked %s %d %s", signal.side.upper(),
                                   signal.quantity, signal.symbol)
                    signal = None
        except Exception:
            logger.exception("risk guard failed — sending nothing this tick")
            signal = None
        if decision_log.isEnabledFor(logging.INFO):
            self._trace("decision", market, portfolio, source="tick",
                        signal=signal.model_dump() if signal else None)
        return signal

    def _select_signal(self, market, portfolio) -> Signal | None:
        self.tick_count += 1
        try:
            if self.finale_mode:
                if (self.finale is None or self.finale_stop.exists() or self.liquidated
                        or self.risk_off or self.in_preopen or self.in_preclose):
                    return None
                self._expire_halts()
                if self.market_halt_until is not None:
                    return None
                return self.finale.select(market, portfolio, self._now(), self.halted,
                                          self.week08_ssr, *self._caps())
            if self.week == 8:
                return self._week08_signal(market, portfolio)
            signal = self._decide(market, portfolio)
        except Exception:
            logger.exception("on_tick failed — sitting out this tick")
            return None
        if signal is None:
            return None
        if signal is self._flash_made:      # built and recorded by _flash_signal
            return signal
        # Fail closed, whatever a future strategy change returns.
        if (signal.side != "buy" or signal.symbol not in TRADABLE
                or signal.quantity != QUANTITY
                or not _valid_price(signal.price)):
            logger.error("Blocked unsafe signal: %s", signal)
            return None
        self._record(signal)
        return signal

    def on_fill(self, side: str, symbol: str, quantity: int,
                price: float) -> None:
        logger.info("FILL %s %d %s @ %.2f", side.upper(), quantity, symbol, price)

    def on_ipo(self, symbol: str, lo: float, hi: float, shares: int,
               data: dict) -> tuple[int, float] | None:
        """Bid the TOP of the range (the sure allocation), in small size."""
        if self.finale_mode or self.guard.tripped:
            return None
        try:
            if (not _valid_price(lo) or not _valid_price(hi) or hi < lo
                    or not isinstance(shares, int) or shares <= 0):
                logger.warning("IPO %s: invalid terms lo=%s hi=%s shares=%s "
                               "— passing", symbol, lo, hi, shares)
                return None
            limit = self.position_limit or DEFAULT_POSITION_LIMIT
            qty = min(IPO_SHARES, shares, limit // 10,
                      int(IPO_MAX_NOTIONAL // hi))
            if qty < 1:
                logger.warning("IPO %s: no affordable size at %.2f — passing",
                               symbol, hi)
                return None
            logger.info("IPO %s: bidding %d @ %.2f (range %.2f–%.2f)",
                        symbol, qty, hi, lo, hi)
            return (qty, hi)
        except Exception:
            logger.exception("on_ipo failed — passing on the deal")
            return None

    def on_event(self, event: str, message: str, data: dict) -> None:
        """Never raises: an exception here would drop the connection."""
        try:
            data = data if isinstance(data, dict) else {}
            logger.info("EVENT %s — %s %s", event, message, data)
            if self.finale is not None:
                if event == "SESSION_PREOPEN":
                    self.finale.new_session()
                elif event == "SESSION_PRECLOSE":
                    self.finale.clear_feed()
                self.finale.event(event, message, data, self._now())
            self._handle_event(event, data)
        except Exception:
            logger.exception("on_event(%s) failed — ignored", event)

    def _handle_event(self, event: str, data: dict) -> None:
        now = self._now()

        if event == "SSR_ON" and isinstance(data.get("symbol"), str):
            self.week08_ssr.add(data["symbol"])
        if event == "SESSION_PREOPEN":
            self.week08_ssr.clear()
        if self.link_router is not None and event == "CALENDAR_EVENT":
            self.link_router.suppress_until = now + 60
            self.link_router.moves.clear()
        if self.link_router is not None and event in ("SESSION_PREOPEN", "SESSION_PRECLOSE", "SESSION_CLOSED"):
            self.link_router.clear()
            self.week08_orders.clear()

        if event == "FLASH":                        # hot path: O(1), first
            self.flashes_seen += 1
            symbol, pct = data.get("symbol"), data.get("pct")
            if (isinstance(symbol, str) and isinstance(pct, (int, float))
                    and not isinstance(pct, bool) and math.isfinite(pct)
                    and pct != 0):
                self.pending_flash = {"symbol": symbol, "pct": float(pct),
                                      "start": data.get("start_price"),
                                      "at": now}
        elif event == "FEE_SCHEDULE":
            taker = data.get("taker")
            if (isinstance(taker, (int, float)) and not isinstance(taker, bool)
                    and math.isfinite(taker) and taker >= 0
                    and taker != self.taker_fee):
                self.taker_fee = float(taker)
                logger.info("TAKER FEE %.0f bp -> liquidity-taking strategies "
                            "%s (fee limit %.0f bp, BCP_TAKING %s)",
                            taker * 1e4,
                            "ON" if TAKING_ENABLED and taker <= MAX_TAKER_FEE
                            else "OFF", MAX_TAKER_FEE * 1e4,
                            "set" if TAKING_ENABLED else "not set")
        elif event == "WEEK_CHANGED":
            self.on_scenario(data)

        # ── session phase ──
        elif event == "SESSION_PREOPEN":
            self._reset_session()                   # a new session starts
            self.guard.reset()
            self.halted.clear()
            self.market_halt_until = None
            self.in_preclose = False
            self.in_preopen = True
            self.preopen_tick = None
            self.active_tick = None
        elif event == "AUCTION_RESULT":
            if data.get("phase", "open") == "open":
                self.in_preopen = False
                self.active_tick = None             # restart the post-cross wait
        elif event == "SESSION_PRECLOSE":
            self.in_preclose = True
            logger.info("Closing auction — no more orders this session")

        # ── halts ──
        elif event == "TRADING_HALT":
            symbol = data.get("symbol")
            if isinstance(symbol, str):
                duration = data.get("duration")
                if not _valid_price(duration):
                    duration = DEFAULT_HALT_SEC
                self.halted[symbol] = now + float(duration) + HALT_GRACE_SEC
                self.resume_queue = [r for r in self.resume_queue
                                     if r["symbol"] != symbol]
                logger.warning("HALT: %s for %.0fs — no orders in it",
                               symbol, duration)
        elif event == "TRADING_RESUMED":
            symbol = data.get("symbol")
            if isinstance(symbol, str):
                self.halted.pop(symbol, None)
                self._queue_resume(symbol, "TRADING_RESUMED")
        elif event == "MARKET_HALT":
            duration = data.get("duration")
            if not _valid_price(duration):
                duration = DEFAULT_HALT_SEC * 3
            self.market_halt_until = now + float(duration) + HALT_GRACE_SEC
            logger.warning("MARKET HALT for %.0fs — no orders at all", duration)
        elif event == "MARKET_RESUMED":
            self.market_halt_until = None
            symbols = data.get("symbols")
            for symbol in symbols if isinstance(symbols, list) else []:
                if isinstance(symbol, str):
                    self.halted.pop(symbol, None)
                    self._queue_resume(symbol, "MARKET_RESUMED")
            self.last_order_tick = -10**9           # trade again right away
            logger.info("RESUMED: market-wide — activity resumes")

        # ── risk ──
        elif event == "LIQUIDATION":
            if data.get("team_id") == self.team_id and self.team_id:
                self.liquidated = True
                logger.error("WE WERE LIQUIDATED — no further orders")
        elif event == "MARGIN_CALL":
            if data.get("team_id", self.team_id) == self.team_id:
                self.risk_off = True
                logger.error("MARGIN CALL — no further buys this session")

        # ── IPO lifecycle (the bid itself is on_ipo) ──
        elif event == "IPO_SUB_RESULT":
            if data.get("ok"):
                logger.info("IPO SUBSCRIPTION ACCEPTED: %s", data.get("symbol"))
            else:
                logger.warning("IPO SUBSCRIPTION REJECTED: %s", data)

        # ── fired earnings and injected shocks ──
        elif event in ("CALENDAR_EVENT", "SHOCK"):
            if event == "CALENDAR_EVENT":
                if data.get("kind") != "earnings":
                    return
                key_id = data.get("tick")
            else:
                key_id = data.get("shock_id")
            symbols = data.get("affected") or [data.get("symbol")]
            if isinstance(symbols, str):
                symbols = [symbols]
            for symbol in symbols:
                if symbol not in TRADABLE:
                    continue
                key = (event, key_id, symbol)
                if key in self.seen_events:
                    continue
                self.seen_events.add(key)
                self.pending_events.append({
                    "symbol": symbol, "event": event,
                    "pct": data.get("pct"), "tick": self.tick_count})
                logger.info("EVENT QUEUED: %s (%s pct=%s)", symbol, event,
                            data.get("pct"))

    # ── called by _SeatBot (things the SDK does not pass to on_event) ───

    def on_scenario(self, scenario: dict) -> None:
        """Pick up the scenario's position limit."""
        self.week = (scenario or {}).get("week", self.week)
        limit = (scenario or {}).get("position_limit")
        if (isinstance(limit, int) and not isinstance(limit, bool)
                and limit > 0 and limit != self.position_limit):
            self.position_limit = limit
            seat_cap, team_cap = self._caps()
            logger.info("POSITION LIMIT %d (week %s) -> our caps: %d per "
                        "seat, %d per team", limit,
                        (scenario or {}).get("week"), seat_cap, team_cap)

    def on_connect(self) -> None:
        """A (re)connection: wait for fresh books before trading again."""
        if self.finale is not None:
            self.finale.clear_feed()
        self.connect_tick = self.tick_count
        self.active_tick = None
        self.in_preopen = False     # the venue re-sends SESSION_PREOPEN
        self.in_preclose = False
        self.taker_fee = DEFAULT_TAKER_FEE

    def on_session_closed(self) -> None:
        if self.link_router is not None:
            self.link_router.clear()
            self.week08_orders.clear()
        logger.info("Session closed — %d taker orders ($%.0f), flashes "
                    "answered %d of %d seen, keeping positions (no close-time "
                    "orders, no cancels)", self.orders_sent, self.spent,
                    self.flash_orders, self.flashes_seen)

    def on_liquidated(self) -> None:
        if not self.liquidated:
            self.liquidated = True
            logger.error("Leaderboard shows us LIQUIDATED — no further orders")

    # ── entry point ─────────────────────────────────────────────────────

    def run(self) -> None:
        """Same as arena.Trader.run(), but on _SeatBot below."""
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(levelname)-7s %(message)s",
                            datefmt="%H:%M:%S")
        asyncio.run(_SeatBot(self).run())


class _SeatPortfolio(Portfolio):
    """The SDK portfolio, plus: do we actually know our positions yet?

    The venue sends no PortfolioUpdate at connect, so a fresh process starts
    with an empty book and would believe it holds nothing. `synced` stays
    False until a PortfolioUpdate or our own leaderboard row has arrived;
    `teammates` holds the other team seats' positions (leaderboard), because
    the venue enforces the position limit across the whole team.
    """

    def __init__(self) -> None:
        super().__init__()
        self.synced: bool = False
        self.teammates: dict[str, int] | None = None

    def apply_server_update(self, update) -> None:
        super().apply_server_update(update)
        self.synced = True


class _Week08Market(MarketData):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.updated = {}
        self.marks = {}

    def update_book(self, snapshot):
        super().update_book(snapshot)
        if self.owner.week == 8:
            now = self.owner._now()
            self.updated[snapshot.symbol] = now
            self.marks[snapshot.symbol] = snapshot.ref_price
            self.owner.link_router.observe(snapshot, now)


class _SeatBot(_AdaptedTraderBot):
    """The SDK bot with four changes, all in this file.

    0. A FLASH is answered from inside the event handler, at once.
    1. No close-time flatten. On SESSION_CLOSED the engine sends one market
       order per held symbol to a venue that is already closed, and every
       one is rejected. Positions carry over between sessions anyway.
    2. The portfolio is synced from the leaderboard (see _SeatPortfolio).
    3. The Trader is told about (re)connects and the scenario.

    NOTE: this subclasses an underscore-prefixed SDK class. If a template
    update renames ``arena.trader._AdaptedTraderBot`` the import fails
    loudly at startup.
    """

    def __init__(self, owner: Trader) -> None:
        super().__init__(owner)
        self.portfolio = _SeatPortfolio()

    async def connect(self) -> None:
        await super().connect()
        self.portfolio.synced = False       # anything may have changed
        self._owner.on_connect()

    async def listen(self) -> None:
        if self._owner.finale_mode:
            self.market = FinaleMarket(self._owner._now)
            await super().listen()
            return
        if self._owner.link_router is None:
            await super().listen()
            return
        self.market = _Week08Market(self._owner)
        self._owner.link_router.clear()
        self._owner.week08_orders.clear()
        try:
            await super().listen()
        finally:
            self._owner.link_router.clear()
            self._owner.week08_orders.clear()

    async def _send(self, msg) -> None:
        if decision_log.isEnabledFor(logging.INFO) and isinstance(msg, (PlaceOrder, IPOSubscribe)):
            self._owner._trace("order_attempt", self.market, self.portfolio,
                               order=msg.model_dump())
        await super()._send(msg)

    def _on_trade(self, msg) -> None:
        super()._on_trade(msg)
        if decision_log.isEnabledFor(logging.INFO) and _engine_config.TEAM_ID in (msg.buyer_id, msg.seller_id):
            self._owner._trace("fill", self.market, self.portfolio, fill=msg.model_dump())

    async def _place_order(self, signal: Signal) -> None:
        if self._owner.finale_mode:
            flattening = self._owner.guard.tripped
            if (self._owner.finale_stop.exists() or not self._session_open
                    or not self.portfolio.synced):
                return
            if not flattening and (self._owner.finale is None
                                   or signal.symbol not in TRADABLE):
                return
        elif not self._owner.guard.tripped and (
                self._owner.week != 8 or self._owner.link_router is None):
            await super()._place_order(signal)
            return
        await self._send(PlaceOrder(
            team_id=_engine_config.TEAM_ID,
            symbol=signal.symbol,
            side=signal.side,
            quantity=signal.quantity,
            price=signal.price,
            order_type="ioc",
        ))

    async def flatten_all_positions(self) -> None:
        return None

    def _on_leaderboard(self, msg) -> None:
        super()._on_leaderboard(msg)
        self._owner.exchange_tick = msg.tick
        try:
            self._sync_from_leaderboard(msg)
        except Exception:
            logger.exception("leaderboard sync failed — ignored")

    def _sync_from_leaderboard(self, msg) -> None:
        me = _engine_config.TEAM_ID
        mine = None
        teammates: dict[str, int] = {}
        for row in list(msg.traders) + list(msg.brokers):
            bot_id = row.get("team_id")
            if bot_id == me:
                mine = row
            elif bot_id in TEAM_BOT_IDS:
                for symbol, qty in (row.get("positions") or {}).items():
                    teammates[symbol] = teammates.get(symbol, 0) + int(qty)
        self.portfolio.teammates = teammates
        if mine is None:
            return
        if mine.get("liquidated"):
            self._owner.on_liquidated()
        # The venue sends PortfolioUpdate only on fills and cash events (once in
        # the three-hour finale), so the loss stop reads equity from here.
        if mine.get("net_worth") is not None:
            self.portfolio._net_worth = float(mine["net_worth"])
        if not self.portfolio.synced:
            self.portfolio.positions = {
                s: int(q) for s, q in (mine.get("positions") or {}).items()}
            self.portfolio.cash = float(mine.get("cash", self.portfolio.cash))
            self.portfolio._net_worth = float(mine.get("net_worth", self.portfolio.cash))
            self.portfolio.realized_pnl = float(mine.get("realized_pnl", 0.0))
            self.portfolio._unrealized_pnl = float(mine.get("unrealized_pnl", 0.0))
            self.portfolio.total_fees_paid = float(mine.get("total_fees_paid", 0.0))
            self.portfolio.synced = True
            logger.info("Portfolio synced from the leaderboard: cash=%.0f, "
                        "%d symbols held", self.portfolio.cash,
                        len(self.portfolio.positions))

    async def _on_session_event(self, msg) -> None:
        try:
            if msg.event == "SESSION_OPEN":
                self._owner.on_scenario((msg.data or {}).get("scenario") or {})
            elif msg.event == "SESSION_CLOSED":
                self._owner.on_session_closed()
        except Exception:
            logger.exception("session hook failed — ignored")
        await super()._on_session_event(msg)
        if self._owner.finale_mode:
            if self._session_open and msg.event.upper() in NEWS_EVENTS | DESK_EVENTS:
                signal = self._owner.on_tick(self.market, self.portfolio)
                if signal is not None:
                    await self._place_order(signal)
            return
        if msg.event == "FLASH" and self._session_open and self._owner.week != 8:
            # Do not wait for the trading loop's next tick: the flash is
            # gone in ~2 s and the reaction time is measured.
            signal = self._owner.take_flash(self.market, self.portfolio)
            if decision_log.isEnabledFor(logging.INFO):
                self._owner._trace("decision", self.market, self.portfolio,
                                   source="flash", exchange_event_tick=(msg.data or {}).get("tick"),
                                   flashed_symbol=(msg.data or {}).get("symbol"),
                                   signal=signal.model_dump() if signal else None)
            if signal is not None:
                try:
                    await self._place_order(signal)
                except Exception:
                    logger.exception("flash order could not be sent")


def _setup_logging() -> None:
    log_dir = pathlib.Path("logs")
    log_dir.mkdir(exist_ok=True)
    team_id = os.environ.get("TEAM_ID", "trader")
    venue = os.environ.get("BCP_VENUE", "")     # set by run_block per venue
    name = f"{team_id}@{venue}" if venue else team_id
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_dir / f"{name}.log")],
        force=True,
    )
    logging.getLogger("trader.trader").setLevel(logging.DEBUG)
    decision_log.addHandler(logging.FileHandler(log_dir / f"{name}.jsonl"))
    decision_log.setLevel(logging.INFO)


if __name__ == "__main__":
    _setup_logging()
    try:
        MyTrader().run()
    except KeyboardInterrupt:
        logger.info("Stopped by Ctrl-C")
