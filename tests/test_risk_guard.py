"""The kill switch: what it refuses, when it fires, and that it stays fired."""

import math
from types import SimpleNamespace

import pytest
from shared.messages import Signal

import team.trader as tt
from team.risk_guard import GuardLimits, RiskGuard
from team.trader import MyTrader

LIMITS = GuardLimits(max_position=10, max_gross=5_000.0, max_daily_loss=1_000.0)


class Book:
    """A market whose quotes are 10 cents either side of a settable mid."""

    def __init__(self, **mids):
        self.mids = mids

    def mid_price(self, symbol):
        return self.mids.get(symbol)

    def best_bid(self, symbol):
        mid = self.mids.get(symbol)
        return None if mid is None else mid - 0.1

    def best_ask(self, symbol):
        mid = self.mids.get(symbol)
        return None if mid is None else mid + 0.1


class Account:
    """Cash plus positions, marked to the Book. fill() settles an order."""

    synced = True
    teammates: dict = {}

    def __init__(self, cash=100_000.0, **positions):
        self.cash, self.positions = cash, positions

    def net_worth(self, market):
        return self.cash + sum(q * (market.mid_price(s) or math.nan)
                               for s, q in self.positions.items() if q)

    def can_buy(self, symbol, qty, price):
        return self.cash >= qty * price * 1.001

    def fill(self, signal):
        signed = signal.quantity if signal.side == "buy" else -signal.quantity
        self.positions[signal.symbol] = self.positions.get(signal.symbol, 0) + signed
        self.cash -= signed * signal.price


def order(side, quantity=1, price=100.0, symbol="AAPL"):
    return Signal(symbol=symbol, side=side, quantity=quantity, price=price)


@pytest.fixture
def guard():
    return RiskGuard(LIMITS)


@pytest.fixture
def eager_bot(monkeypatch):
    """The real MyTrader, with a strategy that wants to buy on every tick."""
    bot = MyTrader()
    bot.guard = RiskGuard(LIMITS)
    bot.strategy_calls = 0

    def always_buy(market, portfolio):
        bot.strategy_calls += 1
        return order("buy", price=market.best_ask("AAPL") or 100.0)

    monkeypatch.setattr(bot, "_select_signal", always_buy)
    return bot


# ── position and gross limits ───────────────────────────────────────────

@pytest.mark.parametrize(("held", "side", "quantity", "allowed"), [
    (0, "buy", 10, True),           # exactly at the cap
    (0, "buy", 11, False),
    (10, "buy", 1, False),
    (-10, "sell", 1, False),        # the cap is on |position|
    (64, "sell", 1, True),          # far over the cap: reducing is always fine
    (-64, "buy", 64, True),
    (5, "sell", 16, False),         # reducing through zero into a big short
])
def test_position_cap_only_refuses_added_risk(guard, held, side, quantity, allowed):
    assert guard.allows(order(side, quantity), Book(AAPL=100.0),
                        Account(AAPL=held)) is allowed


@pytest.mark.parametrize(("other", "allowed"), [(45, True), (46, False), (-46, False)])
def test_gross_cap_counts_every_position_long_or_short(guard, other, allowed):
    # 45 x $100 + 5 x $100 = $5,000, the cap
    market = Book(AAPL=100.0, MSFT=100.0)
    assert guard.allows(order("buy", 5), market, Account(MSFT=other)) is allowed


def test_gross_uses_the_last_good_mark_and_fails_closed_without_one(guard):
    market, account = Book(AAPL=100.0), Account(MSFT=1)
    assert not guard.allows(order("buy"), market, account)      # MSFT never priced
    market.mids["MSFT"] = 100.0
    assert guard.allows(order("buy"), market, account)
    market.mids["MSFT"] = math.nan                              # book vanishes
    assert guard.allows(order("buy"), market, account)


@pytest.mark.parametrize("price", [0.0, -1.0, math.nan, math.inf])
def test_an_order_with_a_bad_price_never_leaves(guard, price):
    bad = SimpleNamespace(symbol="AAPL", side="buy", quantity=1, price=price)
    assert not guard.allows(bad, Book(AAPL=100.0), Account())


# ── daily loss ──────────────────────────────────────────────────────────

@pytest.mark.parametrize(("loss", "fires"), [(999.99, False), (1_000.0, True), (5_000.0, True)])
def test_the_stop_fires_at_the_limit_and_not_before(guard, loss, fires):
    guard.observe(100_000.0)
    guard.observe(100_000.0 - loss)
    assert guard.tripped is fires


@pytest.mark.parametrize("equity", [math.nan, math.inf, None])
def test_an_unknown_equity_is_not_a_loss(guard, equity):
    guard.observe(100_000.0)
    guard.observe(equity)
    assert not guard.tripped and guard.start_equity == 100_000.0


def test_the_bot_trades_then_flattens_then_stays_stopped(eager_bot):
    """P&L is driven through the limit; afterwards nothing restarts the bot."""
    market, account = Book(AAPL=200.0, MSFT=400.0), Account(AAPL=50, MSFT=-10)
    eager_bot.guard.limits = GuardLimits(100, 1e9, 1_000.0)
    first = eager_bot.on_tick(market, account)
    assert first.side == "buy"                                  # healthy: it trades

    market.mids["AAPL"] = 179.0                                 # 50 x -$21 = -$1,050
    calls = eager_bot.strategy_calls
    closing = []
    for _ in range(5):
        signal = eager_bot.on_tick(market, account)
        if signal is not None:
            account.fill(signal)
            closing.append((signal.symbol, signal.side, signal.quantity))
    assert closing == [("AAPL", "sell", 50), ("MSFT", "buy", 10)]
    assert not any(account.positions.values())

    market.mids["AAPL"] = 500.0                                 # full recovery
    account.cash += 1_000_000
    eager_bot.on_connect()                                      # and a reconnect
    assert all(eager_bot.on_tick(market, account) is None for _ in range(500))
    assert eager_bot.strategy_calls == calls                    # strategy never asked


def test_every_other_order_path_is_closed_after_the_stop(eager_bot):
    market, account = Book(AAPL=100.0), Account()
    eager_bot.guard.tripped = True
    eager_bot.pending_flash = {"symbol": "AAPL", "pct": 0.02, "start": 100.0,
                               "at": eager_bot._now()}
    assert eager_bot.take_flash(market, account) is None
    assert eager_bot.on_ipo("LUNA", 45.0, 52.0, 5_000, {}) is None


def test_only_a_new_session_releases_the_stop(eager_bot):
    market, account = Book(AAPL=100.0), Account()
    eager_bot.guard.tripped = True
    for event in ("SESSION_PRECLOSE", "TRADING_RESUMED", "WEEK_CHANGED"):
        eager_bot.on_event(event, "", {"symbol": "AAPL"})
        assert eager_bot.guard.tripped
    eager_bot.on_event("SESSION_PREOPEN", "", {})
    assert not eager_bot.guard.tripped and eager_bot.guard.start_equity is None
    assert eager_bot.on_tick(market, account) is not None


# ── flattening when the venue does not cooperate ────────────────────────

def flatten_orders(guard, market, account, n, **kwargs):
    return [s for _ in range(n)
            if (s := guard.step(market, account, **kwargs)[1]) is not None]


def test_rejected_flattening_orders_are_retried_slowly_and_finitely(guard):
    guard.tripped = True
    sent = flatten_orders(guard, Book(AAPL=100.0), Account(AAPL=5), 1_000)  # no fills
    assert len(sent) == guard.max_attempts
    guard.reset()
    guard.tripped = True
    assert len(flatten_orders(guard, Book(AAPL=100.0), Account(AAPL=5),
                              guard.retry_ticks)) == 1


@pytest.mark.parametrize("obstacle", [
    {"halted": {"AAPL"}}, {"may_send": False}, {"mids": {"AAPL": None}},
    {"mids": {"AAPL": math.nan}},
])
def test_flattening_waits_for_a_tradable_market(guard, obstacle):
    guard.tripped = True
    account = Account(AAPL=5)
    mids = obstacle.pop("mids", {"AAPL": 100.0})
    assert flatten_orders(guard, Book(**mids), account, 200, **obstacle) == []
    (signal,) = flatten_orders(guard, Book(AAPL=100.0), account, 1)
    assert (signal.side, signal.quantity) == ("sell", 5)


# ── limits from the environment, and the live wiring ────────────────────

@pytest.mark.parametrize(("raw", "expected"), [
    ("250", 250.0), ("", 10_000.0), ("nan", 10_000.0), ("-5", 10_000.0), ("abc", 10_000.0)])
def test_limits_come_from_the_environment_and_ignore_nonsense(monkeypatch, raw, expected):
    monkeypatch.setenv("BCP_MAX_DAILY_LOSS", raw)
    assert GuardLimits.from_env().max_daily_loss == expected


def test_live_equity_reaches_the_stop_through_the_leaderboard(monkeypatch):
    """PortfolioUpdate is rare live; the stop must work from the leaderboard."""
    from shared.messages import Leaderboard

    monkeypatch.setattr(tt._engine_config, "TEAM_ID", "butter_chicken_pasta_trader_1")
    bot = tt._SeatBot(MyTrader())
    bot._owner.guard = RiskGuard(LIMITS)
    for equity, tripped in ((480_000.0, False), (478_900.0, True)):
        bot._on_leaderboard(Leaderboard(
            traders=[{"team_id": "butter_chicken_pasta_trader_1", "cash": 240_000.0,
                      "net_worth": equity, "positions": {"AAPL": 5}}],
            brokers=[], exchange_fees=0.0, tick=1))
        bot._owner.on_tick(bot.market, bot.portfolio)
        assert bot._owner.guard.tripped is tripped
