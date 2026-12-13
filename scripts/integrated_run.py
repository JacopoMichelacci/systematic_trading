"""The integrated offline run of HW 9: our bot, 2,000 ticks, seed 7.

    PYTHONPATH=engine:. python scripts/integrated_run.py

Writes artifacts/finale_session.csv (trade log), finale_summary.txt (summary
and P&L plot) and finale_risk_table.md. No network.

The bot is the MyTrader class that ran on Dec 3, with the kill switch on. The
simulator sends no news and quotes a symmetric book, so the finale signals have
nothing to act on there; BCP_TAKING=1 turns on the seed basket and heartbeat,
which the bot uses on venues whose taker fee is at most 50 bp.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import pathlib
import statistics

os.environ["BCP_TAKING"] = "1"
os.environ.pop("BCP_FINALE", None)

import plugins.securities.defaults as securities  # noqa: E402
from arena import as_signal_fn  # noqa: E402
from sim.session import SessionResult, SimSession  # noqa: E402
from team.metrics import fee_split, risk_table  # noqa: E402
from team.trader import MyTrader  # noqa: E402

ARTIFACTS = pathlib.Path(__file__).resolve().parent.parent / "artifacts"
BOT = "my_finale_bot"
SYMBOLS = ["AAPL", "NVDA", "TSLA"]
FEE_RATE = 0.001                    # SimSession's default, split 50/50


def run(n_ticks: int = 2000, seed: int = 7) -> SessionResult:
    """One session. The bot learns the fee through FEE_SCHEDULE, as it does live."""
    bot = MyTrader()
    bot.on_event("FEE_SCHEDULE", "simulator fee", {"taker": FEE_RATE / 2, "rebate": 0.0})
    return SimSession().run(n_ticks=n_ticks, seed=seed, fee_rate=FEE_RATE, verbose=False,
                            strategies=[(BOT, as_signal_fn(bot))], symbols=SYMBOLS)


def table(result: SessionResult) -> str:
    """The risk-adjusted table as Markdown."""
    trader = result.traders[0]
    equity = trader.pnl_curve + [result.leaderboard[0]["net_worth"]]
    risk, fees = risk_table(equity), fee_split(trader.fills, BOT)
    rows = [
        ("Total return", f"{risk['total_return']:+.4%} (${equity[-1] - equity[0]:+,.2f} on ${equity[0]:,.0f})"),
        ("Volatility of returns (per 60-tick snapshot)", f"{risk['vol']:.4%}"),
        ("Sharpe-like ratio (mean / vol, per snapshot, not annualised)", f"{risk['sharpe_like']:+.3f}"),
        ("Max drawdown", f"{risk['max_drawdown']:.4%}"),
        ("Season score (`exchange.scoring.score_equity`)", f"{risk['season_score']:+.3f}"),
        ("Turnover (traded notional / starting equity)", f"{fees['notional'] / equity[0]:.2%} (${fees['notional']:,.0f}, {len(trader.fills)} fills)"),
        ("Taker cost", f"${fees['taker_fees']:.2f}"),
        ("Maker rebate earned", "$0.00 (no passive fills; the simulator pays no rebate)"),
    ]
    return "\n".join(["| Measure | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows]) + "\n"


def dispersion(paths: int = 20) -> str:
    """The same run on other price paths.

    SimSession's `seed` does not reach equity prices (the engine draws those
    from FUNDAMENTAL_SEED), so the path is changed there.
    """
    original, outcomes = securities.FUNDAMENTAL_SEED, []
    try:
        for path in range(1, paths + 1):
            securities.FUNDAMENTAL_SEED = path
            outcomes.append(risk_table(run().traders[0].pnl_curve))
    finally:
        securities.FUNDAMENTAL_SEED = original
    pnl = [o["total_return"] * 100_000 for o in outcomes]
    return (f"\nThe same run on {paths} other price paths: mean P&L ${statistics.fmean(pnl):+,.2f}, "
            f"standard deviation ${statistics.stdev(pnl):,.2f}, range ${min(pnl):+,.2f} to "
            f"${max(pnl):+,.2f}, {sum(p > 0 for p in pnl)} of {paths} positive, worst drawdown "
            f"{max(o['max_drawdown'] for o in outcomes):.3%}.\n")


def main() -> None:
    logging.disable(logging.INFO)
    result = run()
    ARTIFACTS.mkdir(exist_ok=True)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result.print_summary()
        result.plot_pnl()
    result.to_csv(str(ARTIFACTS / "finale_session.csv"))
    (ARTIFACTS / "finale_summary.txt").write_text(out.getvalue())
    report = table(result) + dispersion()
    (ARTIFACTS / "finale_risk_table.md").write_text(report)
    print(out.getvalue() + report)


if __name__ == "__main__":
    main()
