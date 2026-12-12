"""The replay's measuring tools, on a tape small enough to check by hand."""

import pathlib
import sys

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


def test_a_streak_ends_on_a_new_side_or_a_long_gap():
    tape = [desk(1, 1, 5), desk(2, 1, 5), desk(3, -1, 5), desk(4, -1, 5), desk(40, -1, 5), desk(41, -1, 5, "AMD")]
    assert [p.streak for p in fr.desk_trades(tape)] == [1, 2, 1, 2, 1, 1]


def test_following_the_desk_enters_after_the_print_and_never_overlaps():
    rising = [book(t, 100.0 + t) for t in range(40)]
    prints = fr.desk_trades([desk(1, 1, 10), desk(3, 1, 10), desk(10, -1, 10), desk(20, 1, 4)])
    # The print at 3 falls inside the first trade; the sell at 10 is wrong in a rising market.
    assert fr.follow(prints, fr.Marks(rising), lambda p: p.size == 10, 5) == (1, 2)
