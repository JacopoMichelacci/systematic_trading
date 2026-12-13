"""Kill switch: position cap, gross-notional cap and a latched daily-loss stop.

MyTrader.on_tick() asks this guard first, before any signal logic:

    stopped, order = guard.step(market, portfolio, halted)
    if stopped:
        return order            # a flattening order, then None for good

Two rules differ from a naive limit check, both learned from our own logs:

  * The position and gross caps only refuse orders that ADD risk. An order that
    reduces a position is always allowed, however large the position is.
    (On Dec 3 a cap that ignored this kept the bot from trading at all.)
  * The daily-loss stop latches. A recovering P&L, a reconnect or a missing
    price does not release it; only a new session (reset()) does.
"""

from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass, field

from shared.messages import Signal

logger = logging.getLogger("team.trader")


def _positive(value) -> bool:
    """A usable price: a real, finite number above zero."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value > 0)


def _env_float(name: str, default: float) -> float:
    """A positive float from the environment; anything else is the default."""
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if _positive(value) else default


@dataclass(frozen=True)
class GuardLimits:
    """The three hard limits of one seat."""

    max_position: int = 250             # a quarter of the venue limit (four seats)
    max_gross: float = 300_000.0        # sum of |shares| x price
    max_daily_loss: float = 10_000.0    # dollars below the session's first equity

    @classmethod
    def from_env(cls) -> "GuardLimits":
        """Defaults, overridden by BCP_MAX_POSITION / _GROSS / _DAILY_LOSS."""
        return cls(
            max_position=int(_env_float("BCP_MAX_POSITION", cls.max_position)),
            max_gross=_env_float("BCP_MAX_GROSS", cls.max_gross),
            max_daily_loss=_env_float("BCP_MAX_DAILY_LOSS", cls.max_daily_loss),
        )


@dataclass
class RiskGuard:
    """Per-session risk state of one seat. Constant work per held symbol."""

    limits: GuardLimits = field(default_factory=GuardLimits)
    # on_tick calls to wait before re-sending a flattening order (~5 s live),
    # and how often to try: a rejected or halted order must not hot-loop.
    retry_ticks: int = 10
    max_attempts: int = 25

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """A new session: new loss baseline, stop released."""
        self.tripped: bool = False
        self.start_equity: float | None = None
        self.marks: dict[str, float] = {}
        self._tick: int = 0
        self._attempts: dict[str, int] = {}
        self._next_try: dict[str, int] = {}

    # ── measurement ─────────────────────────────────────────────────────

    def observe(self, equity) -> None:
        """Feed one equity reading; trips the stop at the loss limit."""
        if not isinstance(equity, (int, float)) or not math.isfinite(equity):
            return                      # unknown equity is not a loss
        if self.start_equity is None:
            self.start_equity = float(equity)
        loss = self.start_equity - equity
        if not self.tripped and loss >= self.limits.max_daily_loss:
            self.tripped = True
            logger.error("KILL SWITCH: down $%.2f on the session (limit $%.2f) "
                         "— flattening, then no more orders", loss,
                         self.limits.max_daily_loss)

    def _mark(self, market, symbol: str) -> float | None:
        """The last valid mid we saw for a symbol, or None if we never did."""
        mid = market.mid_price(symbol)
        if _positive(mid):
            self.marks[symbol] = float(mid)
        return self.marks.get(symbol)

    def gross(self, market, positions: dict[str, int]) -> float | None:
        """Gross notional, or None while a held symbol has never been priced."""
        total = 0.0
        for symbol, quantity in positions.items():
            if not quantity:
                continue
            mark = self._mark(market, symbol)
            if mark is None:
                return None
            total += abs(quantity) * mark
        return total

    # ── decisions ───────────────────────────────────────────────────────

    def step(self, market, portfolio, halted=(),
             may_send: bool = True) -> tuple[bool, Signal | None]:
        """(stopped?, order). Call once per tick, before any signal logic.

        may_send=False (auction, market-wide halt, manual stop) holds the
        flattening orders back without using up their attempts.
        """
        self._tick += 1
        if getattr(portfolio, "synced", True):
            self.observe(portfolio.net_worth(market))
        if not self.tripped:
            return False, None
        if not may_send:
            return True, None
        return True, self._flatten(market, portfolio, halted)

    def _flatten(self, market, portfolio, halted) -> Signal | None:
        """One closing order for the next position that can trade, else None."""
        for symbol, quantity in sorted(portfolio.positions.items()):
            if (not quantity or symbol in halted
                    or self._tick < self._next_try.get(symbol, 0)
                    or self._attempts.get(symbol, 0) >= self.max_attempts):
                continue
            side = "sell" if quantity > 0 else "buy"
            price = (market.best_bid(symbol) if side == "sell"
                     else market.best_ask(symbol))
            if not _positive(price):
                continue                # nobody to trade with: try again later
            self._attempts[symbol] = self._attempts.get(symbol, 0) + 1
            self._next_try[symbol] = self._tick + self.retry_ticks
            logger.warning("KILL SWITCH FLATTEN %s %d %s @ %.2f", side.upper(),
                           abs(quantity), symbol, price)
            return Signal(symbol=symbol, side=side, quantity=abs(int(quantity)),
                          price=price)
        return None

    def allows(self, signal: Signal, market, portfolio) -> bool:
        """May this order leave? Risk-reducing orders always may."""
        if self.tripped or not _positive(signal.price) or signal.quantity <= 0:
            return False
        own = int(portfolio.positions.get(signal.symbol, 0))
        after = own + (signal.quantity if signal.side == "buy" else -signal.quantity)
        if abs(after) <= abs(own) and own * after >= 0:
            return True
        if abs(after) > self.limits.max_position:
            return False
        others = {s: q for s, q in portfolio.positions.items() if s != signal.symbol}
        gross = self.gross(market, others)
        return (gross is not None
                and gross + abs(after) * signal.price <= self.limits.max_gross)
