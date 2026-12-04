"""Finale decisions through the live seat adapter, with an offline wire."""

from unittest.mock import AsyncMock

import pytest

from shared.messages import BookSnapshot, SessionEvent, parse_message
from team.finale import FinaleMarket, headline_side
from team.trader import MyTrader, _SeatBot


@pytest.fixture
def seat(monkeypatch, tmp_path):
    monkeypatch.setenv("BCP_FINALE", "active")
    owner = MyTrader()
    owner._now = lambda: 100.0
    owner.finale_stop = tmp_path / "STOP"
    bot = _SeatBot(owner)
    bot._session_open = True
    bot.portfolio.synced = True
    bot.portfolio.cash = 250_000
    bot.market = FinaleMarket(owner._now)
    bot._send = AsyncMock()
    return bot


def quote(bot, symbol="AAPL", *, bid_size=10, ask_size=10):
    bot.market.update_book(BookSnapshot(type="book_snapshot", symbol=symbol,
                                        bids=[[99.9, bid_size]], asks=[[100.1, ask_size]],
                                        mid_price=100, spread=0.2))


@pytest.mark.parametrize(("headline", "expected"), [
    ("Apple beats profit estimates", "buy"),
    ("Apple cuts its forecast", "sell"),
    ("Apple meets expectations", None),
    ("Apple beats estimates but cuts guidance", None),
])
def test_headline_sentiment(headline, expected):
    assert headline_side(headline) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(("headline", "expected"), [
    ("AAPL beats estimates", "buy"),
    ("AAPL misses estimates", "sell"),
])
async def test_live_headline_sends_one_ioc(seat, headline, expected):
    quote(seat)
    event = parse_message({"type": "news_headline", "headline": headline})
    await seat._on_session_event(event)
    order = seat._send.await_args.args[0]
    assert (order.symbol, order.side, order.quantity, order.order_type) == ("AAPL", expected, 1, "ioc")
    seat._owner._now = lambda: 101.0
    await seat._on_session_event(event)
    seat._send.assert_awaited_once()


@pytest.mark.asyncio
async def test_neutral_headline_suppresses_desk_trade_on_same_stock(seat):
    quote(seat, bid_size=200)
    await seat._on_session_event(SessionEvent(type="session_event", event="HEADLINE",
                                             message="AAPL meets expectations"))
    seat._send.assert_not_awaited()
    assert seat._owner.on_tick(seat.market, seat.portfolio) is None


@pytest.mark.parametrize("blocked", ["stale", "halt", "kill switch", "unsynced", "short cap"])
def test_desk_sits_out_when_blocked(seat, blocked):
    quote(seat, ask_size=200)
    if blocked == "stale":
        seat._owner._now = lambda: 104.0
    elif blocked == "halt":
        seat._owner.halted["AAPL"] = 110.0
    elif blocked == "kill switch":
        seat._owner.finale_stop.touch()
    elif blocked == "unsynced":
        seat.portfolio.synced = False
    else:
        seat.portfolio.positions["AAPL"] = -8
    assert seat._owner.on_tick(seat.market, seat.portfolio) is None


def test_desk_follows_pressure_and_skips_future(seat):
    quote(seat, "ARENA-10", ask_size=500)
    assert seat._owner.on_tick(seat.market, seat.portfolio) is None
    quote(seat, bid_size=100)
    signal = seat._owner.on_tick(seat.market, seat.portfolio)
    assert (signal.symbol, signal.side, signal.quantity) == ("AAPL", "buy", 1)
