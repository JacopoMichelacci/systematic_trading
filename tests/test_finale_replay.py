"""The replay's measuring tools, on a tape small enough to check by hand."""

import pathlib
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import finale_replay as fr  # noqa: E402


def book(tick, price, symbol="AAPL"):
    return {"ts": float(tick), "tick": tick, "msg": {"type": "book_snapshot", "symbol": symbol, "ref_price": price}}


def desk(tick, side, size, symbol="AAPL"):
    ids = {"buyer_id": "house_desk", "seller_id": "x"} if side > 0 else {"buyer_id": "x", "seller_id": "house_desk"}
    return {"ts": float(tick), "tick": tick, "msg": {"type": "trade_execution", "symbol": symbol, "quantity": size, **ids}}


def test_moves_use_the_last_mark_and_never_leave_the_recording():
    marks = fr.Marks([book(10, 100.0), book(20, 110.0)])
    assert marks.move("AAPL", 10, 20) == pytest.approx(0.10)
    assert marks.move("AAPL", 12, 19) == 0.0
    assert marks.move("AAPL", 15, 21) is None and marks.move("AAPL", 9, 15) is None


def test_a_tell_is_scored_by_what_the_desk_does_next():
    tape = [desk(1, 1, 3), desk(4, -1, 15), desk(5, -1, 15),    # tell, then selling
            desk(30, 1, 5), desk(30, 1, 9),                     # 14 shares in one tick: not a tell
            desk(60, -1, 4)]                                    # nothing follows
    (moment,) = fr.tell_moments(tape)
    assert (moment.tick, moment.side) == (1, -1)


def test_orders_are_graded_on_their_net_side_within_five_ticks():
    def order(tick, side, symbol="AAPL"):
        return SimpleNamespace(tick=int(tick), ts=tick, side=side, symbol=symbol)

    moments = [SimpleNamespace(symbol="AAPL", tick=10, ts=10.2, side=-1)]
    assert fr.graded([order(11, -1)], moments) == (1, 1)
    assert fr.graded([order(10.7, -1)], moments) == (1, 1)      # same tick, after the print
    assert fr.graded([order(11, 1), order(12, 1), order(15, -1)], moments) == (0, 1)
    assert fr.graded([order(10, -1), order(16, -1), order(11, -1, "AMD")], moments) == (0, 0)
