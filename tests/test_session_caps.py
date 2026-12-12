"""BCP_SESSION_CAPS: measure the finale caps on what this session added.

On Dec 3 the bot joined holding about $236,000 of stock. Its $12,000 gross cap
and 12-share cap counted that inherited stock, so no order could pass.
"""

from types import SimpleNamespace

import pytest
from shared.messages import BookSnapshot

from team.finale import MAX_SHARES, FinaleMarket, FinaleStrategy
from team.trader import TRADABLE, MyTrader

PRICES = {"MSFT": 380.0, "AAPL": 284.0, "NVDA": 119.0, "TSLA": 250.0}
CARRIED = {symbol: round(59_000 / price) for symbol, price in PRICES.items()}  # $236k


class Session:
    """Drives FinaleStrategy.select() with a fake clock and instant fills."""

    def __init__(self, positions, **options):
        self.now = 100.0
        self.market = FinaleMarket(lambda: self.now)
        self.strategy = FinaleStrategy(frozenset(TRADABLE), **options)
        self.account = SimpleNamespace(synced=True, cash=237_000.0, teammates={},
                                       positions=dict(positions))

    def tick(self, symbol, side):
        """One decision on a book that leans hard to one side."""
        self.now += 10.0
        for name, price in PRICES.items():
            bid, ask = (200, 10) if side == "buy" else (10, 200)
            if name != symbol:
                bid = ask = 10
            self.market.update_book(BookSnapshot(
                type="book_snapshot", symbol=name, bids=[[price - 0.05, bid]],
                asks=[[price + 0.05, ask]], mid_price=price, spread=0.1))
        signal = self.strategy.select(self.market, self.account, self.now, {}, set(), 1000, 5000)
        if signal:
            delta = 1 if signal.side == "buy" else -1
            self.account.positions[signal.symbol] = self.account.positions.get(signal.symbol, 0) + delta
        return signal and (signal.symbol, signal.side)


# ── OFF, the default: exactly the bot that ran on Dec 3 ─────────────────

def test_the_flag_is_off_by_default(monkeypatch):
    monkeypatch.setenv("BCP_FINALE", "active")
    monkeypatch.delenv("BCP_SESSION_CAPS", raising=False)
    assert MyTrader().finale.session_caps is False
    monkeypatch.setenv("BCP_SESSION_CAPS", "1")
    assert MyTrader().finale.session_caps is True


@pytest.mark.parametrize("options", [{}, {"session_caps": False}])
def test_off_path_is_unchanged(options):
    # With a carried book: silent, as in the finale.
    carried = Session(CARRIED, **options)
    assert [carried.tick(s, side) for s in PRICES for side in ("buy", "sell")] == [None] * 8
    # With a flat book: 12 shares, then the cap, as before.
    flat = Session({}, **options)
    assert [flat.tick("NVDA", "buy") for _ in range(14)] == [("NVDA", "buy")] * MAX_SHARES + [None] * 2


# ── ON ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("symbol", sorted(PRICES))
def test_on_trades_around_a_carried_book(symbol, side):
    assert Session(CARRIED, session_caps=True).tick(symbol, side) == (symbol, side)


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_on_still_caps_the_shares_added_this_session(side):
    session = Session(CARRIED, session_caps=True)
    assert [session.tick("NVDA", side) for _ in range(14)].count(None) == 14 - MAX_SHARES
    assert abs(session.account.positions["NVDA"] - CARRIED["NVDA"]) == MAX_SHARES


def test_on_still_caps_the_dollars_added_this_session():
    session = Session(CARRIED, session_caps=True)
    sent = [session.tick(symbol, "buy") for symbol in PRICES for _ in range(12)]
    added = sum((session.account.positions[s] - CARRIED[s]) * p for s, p in PRICES.items())
    assert None in sent and 11_000 < added <= 12_000


def test_on_matches_off_when_the_session_starts_flat():
    script = [(s, side) for s in PRICES for side in ("buy", "buy", "sell") for _ in range(5)]
    on, off = Session({}, session_caps=True), Session({})
    assert [on.tick(*step) for step in script] == [off.tick(*step) for step in script]


def test_on_the_whole_bot_trades_a_carried_book(monkeypatch, tmp_path):
    """The kill switch's own limits must not silence the bot the way the old caps did."""
    monkeypatch.setenv("BCP_FINALE", "active")
    monkeypatch.setenv("BCP_SESSION_CAPS", "1")
    session, bot = Session(CARRIED), MyTrader()
    bot._now, bot.finale_stop = (lambda: session.now), tmp_path / "STOP"
    session.account.net_worth = lambda market: 473_000.0
    session.tick("MSFT", "buy")                     # old caps: silent, but fills the books
    signal = bot.on_tick(session.market, session.account)
    assert (signal.symbol, signal.side) == ("MSFT", "buy")
