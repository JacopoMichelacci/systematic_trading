"""Signal math on hand-built inputs, and P&L arithmetic checked by hand."""

import pytest
from exchange.server import Portfolio
from shared.messages import BookSnapshot
from shared.orderbook import Trade

from team.finale import FinaleMarket, headline_side
from team.metrics import equity_from_console, fee_split, risk_table, snapshots


@pytest.mark.parametrize(("bid_size", "ask_size", "micro", "expected"), [
    (30, 10, 100.5, 0.7 * 0.5 + 0.3 * 0.5),     # both lean to the bid
    (10, 30, 99.5, -0.5),                       # mirror image
    (10, 10, 100.0, 0.0),
    (30, 10, 99.0, 0.5),                        # microprice at the touch: imbalance only
    (30, 10, 0.0, 0.5),                         # no microprice: imbalance only
])
def test_desk_pressure(bid_size, ask_size, micro, expected):
    market = FinaleMarket(lambda: 0.0)
    market.update_book(BookSnapshot(
        type="book_snapshot", symbol="AAPL", bids=[[99.0, bid_size]], asks=[[101.0, ask_size]],
        mid_price=100.0, spread=2.0, microprice=micro))
    assert market.desk_pressure("AAPL") == pytest.approx(expected)


def test_desk_pressure_of_an_unknown_symbol_is_neutral():
    class Quoted(FinaleMarket):
        best_bid = best_ask = lambda self, symbol: 1.0

    assert Quoted(lambda: 0.0).desk_pressure("AAPL") == 0.0


@pytest.mark.parametrize(("headline", "side"), [
    # the four finale headlines the lexicon took a side on
    ("Alphabet recalls streaming tier over safety concerns", "sell"),
    ("Netflix Q2 EPS of $4.81 misses consensus by 2.9%", "sell"),
    ("Apple suffers data breach affecting 7 million users", "sell"),
    ("NVDA earnings surge 2.7% on strong AI accelerator sales", "buy"),
    # neutral ones it was right to skip
    ("Microsoft dividend unchanged at $5.29; record date set", None),
    ("Tesla to hold annual meeting virtually", None),
])
def test_headlines_from_the_live_tape(headline, side):
    assert headline_side(headline) == side


def test_round_trip_accounting_by_hand():
    book = Portfolio(team_id="t", role="trader", level=1, cash=1_000.0)
    book.apply_buy("AAPL", 100.0, 4, fee=0.40)
    book.apply_buy("AAPL", 110.0, 4, fee=0.44)              # average cost 105
    book.apply_sell("AAPL", 120.0, 6, fee=0.72)             # 6 x (120 - 105) = 90
    assert book.realized_pnl == pytest.approx(90.0)
    assert book.positions["AAPL"] == 2
    assert book.cash == pytest.approx(1_000 - 400 - 440 + 720 - 1.56)
    assert book.net_worth({"AAPL": 120.0}) == pytest.approx(1_000 + 90 + 2 * 15 - 1.56)


def test_short_round_trip_accounting_by_hand():
    book = Portfolio(team_id="t", role="trader", level=1, cash=1_000.0)
    book.apply_sell("AAPL", 100.0, 3, fee=0.0)
    book.apply_buy("AAPL", 90.0, 3, fee=0.0)
    assert book.realized_pnl == pytest.approx(30.0)
    assert book.cash == pytest.approx(1_030.0)


def test_risk_table_by_hand():
    table = risk_table([100.0, 110.0, 99.0], every=1)       # returns +10%, -10%
    assert table["total_return"] == pytest.approx(-0.01)
    assert table["vol"] == pytest.approx(0.10)
    assert table["sharpe_like"] == pytest.approx(0.0)
    assert table["max_drawdown"] == pytest.approx(0.10)


def test_drawdown_between_snapshots_is_not_missed():
    equity = [100.0] * 30 + [50.0] + [100.0] * 30
    assert risk_table(equity, every=60)["max_drawdown"] == pytest.approx(0.5)


@pytest.mark.parametrize(("n", "every", "expected"), [
    (1, 3, [0]), (4, 3, [0, 3]), (5, 3, [0, 3, 4]), (0, 3, [])])
def test_snapshots_keep_the_first_and_last_point(n, every, expected):
    assert snapshots(list(range(n)), every) == expected


def test_fee_split_separates_taker_from_maker():
    def trade(buyer, seller, aggressor):
        return Trade(trade_id="x", symbol="AAPL", price=100.0, quantity=2, buyer_id=buyer,
                     seller_id=seller, aggressor=aggressor, fee=0.2, timestamp=0.0)

    fills = [trade("me", "mm", "buy"), trade("mm", "me", "sell"), trade("me", "x", "sell")]
    assert fee_split(fills, "me") == pytest.approx(
        {"taker_fees": 0.2, "maker_fees": 0.1, "notional": 600.0})


def test_equity_is_read_from_a_console_log_up_to_the_close():
    text = ("Tick 10  rank=#?  net_worth=$473,128.68  realized_pnl=+201.41\n"
            "13:32:36 INFO noise\n"
            "Tick 11  rank=#3  net_worth=$473,064.77  realized_pnl=+201.41\n")
    assert equity_from_console(text) == [(10, 473_128.68), (11, 473_064.77)]
    assert equity_from_console(text, last_tick=10) == [(10, 473_128.68)]
