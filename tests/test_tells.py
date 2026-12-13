"""Reading the desk's tells, and the flag that lets the bot trade them."""

from types import SimpleNamespace

import pytest
from shared.messages import BookSnapshot, TradeExecution

from team.finale import FinaleMarket, FinaleStrategy
from team.tells import DESK, TellReader
from team.trader import TRADABLE, MyTrader


def feed(prints):
    """Run (time, side, shares) desk prints through a reader; collect its calls."""
    reader, out = TellReader(), []
    for now, side, shares in prints:
        out += reader.calls(now)
        ids = (DESK, "mm") if side > 0 else ("mm", DESK)
        reader.on_print("AAPL", *ids, shares, now)
    return out + reader.calls(1e9)


@pytest.mark.parametrize(("size", "same", "opposite"), [
    (1, 1, 1), (2, -1, -1), (3, None, -1), (4, -1, None),
    (5, None, 1), (6, 1, None), (7, -1, -1), (8, 1, 1)])
def test_meaning_depends_on_size_and_on_the_previous_tell(size, same, opposite):
    """`same` follows a buy with a buy; `opposite` follows a buy with a sell."""
    expected = [] if same is None else [("AAPL", same)]
    assert feed([(0, 1, 5), (10, 1, size)]) == expected
    expected = [] if opposite is None else [("AAPL", opposite)]
    assert feed([(0, 1, 5), (10, -1, size)]) == expected


def test_the_first_tell_of_a_stock_makes_no_call():
    assert feed([(0, 1, 1)]) == []


def test_fills_of_one_tick_are_one_order():
    assert feed([(0, 1, 5), (10, 1, 5), (10.1, 1, 15)]) == []        # 20 shares: not a tell
    assert feed([(0, 1, 5), (10, 1, 5), (10.1, 1, 3)]) == [("AAPL", 1)]   # 8 shares


def test_large_orders_do_not_change_the_previous_side():
    assert feed([(0, 1, 5), (3, -1, 18), (4, -1, 18), (30, 1, 1)]) == [("AAPL", 1)]


def test_other_traders_are_ignored():
    reader = TellReader()
    for now in (0, 10):
        reader.on_print("AAPL", "smo_trader_1", "house_bots_broker", 1, now)
    assert reader.calls(100) == []


@pytest.fixture
def decide():
    """Two desk buys of one share, then one decision: the model says buy."""
    def run(**options):
        now = [0.0]
        market = FinaleMarket(lambda: now[0])
        strategy = FinaleStrategy(frozenset(TRADABLE), **options)
        for now[0] in (0.0, 10.0):
            market.update_trade(TradeExecution(
                trade_id="t", symbol="AAPL", price=100.0, quantity=1, buyer_id=DESK,
                seller_id="mm", aggressor="buy", fee=0.0))
            strategy.select(market, account, now[0] + 1, {}, set(), 100, 500)
        now[0] = 11.0
        market.update_book(BookSnapshot(type="book_snapshot", symbol="AAPL", bids=[[99.9, 10]],
                                        asks=[[100.1, 10]], mid_price=100, spread=0.2))
        return strategy.select(market, account, 11.0, {}, set(), 100, 500)

    account = SimpleNamespace(synced=True, cash=250_000.0, teammates={}, positions={})
    return run


def test_the_bot_trades_a_call_only_with_the_flag_on(decide, monkeypatch):
    assert decide() is None
    signal = decide(tell_model=True)
    assert (signal.symbol, signal.side, signal.quantity) == ("AAPL", "buy", 1)
    monkeypatch.setenv("BCP_FINALE", "active")
    monkeypatch.delenv("BCP_TELL_MODEL", raising=False)
    assert MyTrader().finale.tell_model is False
