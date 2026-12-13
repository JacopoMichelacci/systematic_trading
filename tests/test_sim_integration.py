"""The bot inside the offline simulator: it trades, adds up, and repeats."""

import plugins.securities.defaults as securities
import pytest
from arena import as_signal_fn
from sim.session import SimSession

import team.trader as tt
from team.risk_guard import GuardLimits, RiskGuard
from team.trader import MyTrader

BOT = "my_bot"


@pytest.fixture
def run_sim(monkeypatch):
    """Run a fresh MyTrader in taking mode at the simulator's 5 bp taker fee."""
    monkeypatch.setattr(tt, "TAKING_ENABLED", True)

    def run(seed, ticks=400, limits=None, symbols=("AAPL",)):
        bot = MyTrader()
        if limits is not None:
            bot.guard = RiskGuard(limits)
        bot.on_event("FEE_SCHEDULE", "", {"taker": 0.0005})
        result = SimSession().run(n_ticks=ticks, seed=seed, verbose=False,
                                  strategies=[(BOT, as_signal_fn(bot))], symbols=list(symbols))
        row = next(r for r in result.leaderboard if r["team_id"] == BOT)
        return bot, result, row

    return run


def test_the_bot_trades_and_its_books_reconcile(run_sim):
    _, result, row = run_sim(seed=3, ticks=1_000)
    fills = result.traders[0].fills
    assert fills and row["positions"]["AAPL"] == sum(t.quantity for t in fills)
    paid = sum(t.price * t.quantity + t.fee / 2 for t in fills)
    assert row["cash"] == pytest.approx(100_000 - paid, abs=0.01)
    assert row["net_worth"] == pytest.approx(
        row["cash"] + row["positions"]["AAPL"] * result.exchange.ref_prices["AAPL"], abs=0.01)


def test_session_is_deterministic_under_a_seed(run_sim, monkeypatch):
    """Same seeds, same result. The bot must have traded, or this proves nothing,
    and another price path must give another result. SimSession's `seed` does not
    reach equity prices: the engine draws those from FUNDAMENTAL_SEED."""
    (_, a, _), (_, b, _) = run_sim(3), run_sim(3)
    monkeypatch.setattr(securities, "FUNDAMENTAL_SEED", 99)
    _, c, _ = run_sim(3)
    assert a.traders[0].fills
    assert [r["net_worth"] for r in a.leaderboard] == [r["net_worth"] for r in b.leaderboard]
    assert a.traders[0].pnl_curve == b.traders[0].pnl_curve
    assert a.traders[0].pnl_curve != c.traders[0].pnl_curve


def test_the_kill_switch_fires_and_holds_inside_the_simulator(run_sim):
    """A one-cent loss limit: the first losing tick must end the session."""
    bot, result, row = run_sim(3, ticks=1_000, limits=GuardLimits(max_daily_loss=0.01))
    fills = result.traders[0].fills
    assert bot.guard.tripped
    assert fills[-1].seller_id == BOT and not row["positions"].get("AAPL")
    curve = result.traders[0].pnl_curve
    assert curve[-500:] == [curve[-1]] * 500                     # flat book, no more orders


def test_the_finale_signals_are_silent_in_the_simulator(run_sim, monkeypatch):
    """SimSession has no news and a symmetric book: finale mode does nothing.
    This is why the integrated run uses the taking strategies."""
    monkeypatch.setenv("BCP_FINALE", "active")
    _, result, _ = run_sim(3)
    assert result.traders[0].fills == []
