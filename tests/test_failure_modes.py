"""Broken markets and broken connections. Two of these back docs/RUNBOOK.md.

The finale bot is driven with a fake clock and an offline wire: no network.
"""

import asyncio
import json
import math

import pytest
import trader.trader as engine
from shared.messages import BookSnapshot, Leaderboard, SessionEvent

import team.trader as tt
from team.finale import FinaleMarket
from team.trader import MyTrader, _SeatBot, _SeatPortfolio

SEAT = "butter_chicken_pasta_trader_1"


def snapshot(symbol="AAPL", bid=99.9, ask=100.1, bid_size=90, ask_size=10):
    """A bid-heavy book (the desk signal says buy). None empties a side."""
    return BookSnapshot(
        type="book_snapshot", symbol=symbol,
        bids=[] if bid is None else [[bid, bid_size]],
        asks=[] if ask is None else [[ask, ask_size]],
        mid_price=((bid or ask or 0.0) + (ask or bid or 0.0)) / 2, spread=0.2)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def bot(monkeypatch, tmp_path, clock):
    """The finale bot: flat, funded and synced."""
    monkeypatch.setenv("BCP_FINALE", "active")
    owner = MyTrader()
    owner._now = clock
    owner.finale_stop = tmp_path / "STOP"
    return owner


@pytest.fixture
def account():
    portfolio = _SeatPortfolio()
    portfolio.cash = portfolio._net_worth = 250_000.0
    portfolio.teammates, portfolio.synced = {}, True
    return portfolio


@pytest.fixture
def market(clock):
    return FinaleMarket(clock)


# ── edge cases ──────────────────────────────────────────────────────────

def test_control_a_healthy_book_is_traded(bot, market, account):
    """Every None below means something only because this one is an order."""
    market.update_book(snapshot())
    signal = bot.on_tick(market, account)
    assert (signal.symbol, signal.side, signal.quantity, signal.price) == ("AAPL", "buy", 1, 100.1)


@pytest.mark.parametrize("book", [
    pytest.param({"bid": None, "ask": None}, id="empty book"),
    pytest.param({"ask": None}, id="no asks"),
    pytest.param({"bid": None}, id="no bids"),
    pytest.param({"bid": 0.0, "ask": 0.0}, id="zero price"),
    pytest.param({"bid": math.nan, "ask": math.nan}, id="NaN price"),
    pytest.param({"ask": math.inf}, id="infinite ask"),
    pytest.param({"bid": 100.2, "ask": 100.1}, id="crossed book"),
    pytest.param({"bid": 90.0, "ask": 100.0}, id="10% spread"),
])
def test_a_broken_book_gives_no_order(bot, market, account, book):
    market.update_book(snapshot(**book))
    assert bot.on_tick(market, account) is None


@pytest.mark.parametrize("cash", [0.0, 100.0, 20_000.0, math.nan])
def test_insufficient_or_unknown_cash_gives_no_order(bot, market, account, cash):
    account.cash = cash
    market.update_book(snapshot())
    assert bot.on_tick(market, account) is None


class HostileMarket(FinaleMarket):
    """Failure injection: every query raises."""

    def _boom(self, *args):
        raise RuntimeError("market data failed")

    mid_price = best_bid = best_ask = desk_pressure = order_book_imbalance = _boom


def test_a_market_that_raises_never_kills_the_bot(bot, clock, account):
    broken = HostileMarket(clock)
    broken.updated = {"AAPL": clock.now}
    account.positions = {"AAPL": 5}
    assert [bot.on_tick(broken, account) for _ in range(20)] == [None] * 20
    healthy = FinaleMarket(clock)
    healthy.update_book(snapshot())
    account.positions = {}
    assert bot.on_tick(healthy, account) is not None             # and it recovers


@pytest.mark.asyncio
async def test_a_none_decision_puts_nothing_on_the_wire(bot):
    """Async: a headline we abstain on reaches the bot and sends no order."""
    seat, sent = _SeatBot(bot), []

    async def capture(message):
        sent.append(message)

    seat._send = capture
    seat._session_open = seat.portfolio.synced = True
    seat.market = FinaleMarket(bot._now)
    seat.market.update_book(snapshot())
    await seat._on_session_event(SessionEvent(
        event="NEWS", message="", data={"symbol": "AAPL", "headline": "Apple to hold annual meeting"}))
    assert sent == []
    await seat._on_session_event(SessionEvent(
        event="NEWS", message="", data={"symbol": "AAPL", "headline": "Apple beats estimates"}))
    assert [(m.symbol, m.side, m.order_type) for m in sent] == [("AAPL", "buy", "ioc")]


# ── run-book 1: the book disappeared / the price went stale ─────────────

def test_runbook_book_goes_stale_then_comes_back(bot, market, account, clock):
    market.update_book(snapshot())
    clock.now += 3.1                                # snapshots stop arriving
    assert all(bot.on_tick(market, account) is None for _ in range(50))
    market.update_book(snapshot(bid=None, ask=None))            # then empty
    assert bot.on_tick(market, account) is None
    market.update_book(snapshot(bid=math.nan, ask=math.nan))    # then NaN
    assert bot.on_tick(market, account) is None
    market.update_book(snapshot())                  # quotes return: no restart needed
    assert bot.on_tick(market, account) is not None


# ── run-book 2: my bot disconnected ─────────────────────────────────────

class ScriptedSocket:
    """A websocket that plays its script, then closes cleanly."""

    def __init__(self, script, pause):
        self.script, self.pause = list(script), pause
        self.sent, self.sent_at_step, self.step = [], [], 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        await self.pause(0.03)                      # let the trading loop tick
        if self.step == len(self.script):
            raise StopAsyncIteration
        self.step += 1
        return self.script[self.step - 1].model_dump_json()

    async def send(self, raw):
        self.sent.append(json.loads(raw))
        self.sent_at_step.append(self.step)

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_runbook_disconnect_reconnects_and_waits_for_positions(monkeypatch, bot, clock):
    """Socket drops mid-session: the bot reconnects by itself, sends nothing
    until the leaderboard tells it what it holds, and a fired kill switch is
    still fired on the new connection."""
    real_sleep = asyncio.sleep

    async def fast_sleep(delay, *args):
        await real_sleep(min(delay, 0.005))

    monkeypatch.setattr(asyncio, "sleep", fast_sleep)
    monkeypatch.setattr(tt._engine_config, "TEAM_ID", SEAT)
    opened = SessionEvent(event="SESSION_OPEN", message="", data={})
    positions = Leaderboard(traders=[{"team_id": SEAT, "cash": 250_000.0,
                                      "net_worth": 250_000.0, "positions": {}}],
                            brokers=[], exchange_fees=0.0, tick=1)
    script = [opened, snapshot(), positions, snapshot()]        # positions at step 3
    sockets = [ScriptedSocket(script, real_sleep) for _ in range(3)]
    used = []
    exhausted = asyncio.Event()

    async def connect(_url):
        if len(used) == 2:
            bot.guard.tripped = True                # fires before connection 3
        if len(used) == len(sockets):
            exhausted.set()
            await asyncio.Event().wait()
        clock.now += 10                             # past the order throttle
        used.append(sockets[len(used)])
        return used[-1]

    monkeypatch.setattr(engine.websockets, "connect", connect)
    runner = asyncio.create_task(_SeatBot(bot).run())
    try:
        await asyncio.wait_for(exhausted.wait(), timeout=10)
    finally:
        runner.cancel()

    assert [s.sent[0]["type"] for s in sockets] == ["handshake"] * 3
    for socket in sockets[:2]:                      # traded, dropped, traded again
        orders = list(zip(socket.sent, socket.sent_at_step))[1:]
        assert orders and all(m["type"] == "place_order" and step >= 3 for m, step in orders)
    assert len(sockets[2].sent) == 1                # kill switch survived
