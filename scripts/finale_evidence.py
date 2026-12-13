"""Rebuild every finale number in POSTMORTEM.md from the committed seat logs.

    PYTHONPATH=engine:. python scripts/finale_evidence.py     (needs matplotlib)

Reads phase5/logs and phase5/headlines_labelled.csv; writes phase5/EVIDENCE.md
and phase5/finale_equity.png. The input is our own seats' logs, not the venue's
session recording, so it shows what our bots saw and did, not other teams.
"""

from __future__ import annotations

import csv
import pathlib
import re

from team.finale import MAX_GROSS, headline_side
from team.metrics import equity_from_console, risk_table

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOGS = ROOT / "phase5" / "logs"
SEATS = [f"butter_chicken_pasta_trader_{n}" for n in (1, 2, 3)]
BLOCK_SECONDS = 3 * 3600                    # 13:00:00 to 16:00:00 CT
CLOSE_TICK = 3170393                        # last leaderboard before open play
ECON_TICK, TSLA_TICK = 3167191, 3168391     # 'tick' of the two CALENDAR_EVENTs
W7_OPEN, W7_CLOSE = 2498490, 2500127       # week 7: 15:40 pre-open to 16:30, without the share grant


def seconds(clock: str) -> int:
    hours, minutes, secs = map(int, clock.split(":"))
    return hours * 3600 + minutes * 60 + secs


def grid(path: list[tuple[int, float]], every: int = 60) -> list[float]:
    """Equity on the season's 60-tick snapshot grid."""
    out, due = [], path[0][0]
    for tick, value in path:
        if tick >= due:
            out.append(value)
            due = tick + every
    return out


def equity_at(path: list[tuple[int, float]], tick: int) -> float:
    return [value for t, value in path if t <= tick][-1]


def behaviour() -> list[str]:
    rows = ["| Seat | Connected (CT) | Share of the 3 h | Reconnects | Orders | Fills | Rejects | Flashes seen |",
            "|---|---|---:|---:|---:|---:|---:|---:|"]
    for seat in [*SEATS, "butter_chicken_pasta_broker"]:
        text = (LOGS / f"{seat}.log").read_text()
        joined = re.findall(r"^(\S+) .*Connected to", text, re.M)
        share = (seconds("16:00:00") - seconds(joined[0])) / BLOCK_SECONDS
        rows.append(
            f"| {seat.removeprefix('butter_chicken_pasta_')} | {joined[0]} to the close | {share:.1%} "
            f"| {len(joined) - 1} | {len(re.findall(r'FINALE (?:NEWS|TELL|BOOK) ORDER', text))} "
            f"| {text.count('Fill:')} | {text.count('Exchange error')} | {text.count('EVENT FLASH')} |")
    return rows


def headlines() -> list[str]:
    with open(ROOT / "phase5" / "headlines_labelled.csv", newline="") as handle:
        tape = list(csv.DictReader(handle))
    rows = ["| Time | Stock | Headline | Label | Lexicon |", "|---|---|---|---|---|"]
    directional = hit = wrong = quiet = 0
    for item in tape:
        called = headline_side(item["headline"]) or "none"
        rows.append(f"| {item['time_ct']} | {item['symbol']} | {item['headline']} "
                    f"| {item['direction']} | {called} |")
        if item["direction"] == "none":
            quiet += called == "none"
        else:
            directional += 1
            hit += called == item["direction"]
            wrong += called not in (item["direction"], "none")
    neutral = len(tape) - directional
    return [f"{len(tape)} headlines: {directional} with a direction, {neutral} without. The lexicon "
            f"called {hit} of {directional} directional headlines correctly ({hit / directional:.0%}), "
            f"{wrong} wrongly, and abstained on the other {directional - hit - wrong}. It abstained on "
            f"{quiet} of {neutral} neutral ones. The labels are ours, by hand, after the block.", "", *rows]


def result(paths: dict[str, list[tuple[int, float]]]) -> list[str]:
    rows = ["| Session and seat | First equity | Last equity | Return | Vol per snapshot | Mean / vol | Max drawdown | Season score |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for seat, path in paths.items():
        table, every_point = risk_table(grid(path), 1), risk_table([v for _, v in path], 1)
        first, last = path[0][1], path[-1][1]
        rows.append(f"| {seat} | ${first:,.0f} | ${last:,.0f} "
                    f"| {last / first - 1:+.2%} | {table['vol']:.3%} | {table['sharpe_like']:.3f} "
                    f"| {every_point['max_drawdown']:.2%} | {table['season_score']:.3f} |")
    return rows


def attribution(path: list[tuple[int, float]]) -> list[str]:
    marks = [("Join to the econ print", path[0][0], ECON_TICK),
             ("Econ print, +3.3% market-wide (60 ticks)", ECON_TICK, ECON_TICK + 60),
             ("Until TSLA earnings", ECON_TICK + 60, TSLA_TICK),
             ("TSLA earnings, +8.4% (120 ticks)", TSLA_TICK, TSLA_TICK + 120),
             ("Rest of the block", TSLA_TICK + 120, CLOSE_TICK)]
    rows = ["| Window (trader_1) | Change in equity |", "|---|---:|"]
    rows += [f"| {name} | ${equity_at(path, b) - equity_at(path, a):+,.0f} |" for name, a, b in marks]
    return rows + [f"| **Total** | **${path[-1][1] - path[0][1]:+,.0f}** |"]


def why_no_orders() -> str:
    text = (LOGS / f"{SEATS[0]}.log").read_text()
    cash = float(re.search(r"synced from the leaderboard: cash=(\d+)", text)[1])
    worth = equity_from_console((LOGS / f"console_{SEATS[0]}.log").read_text())[0][1]
    return (f"At connect trader_1 had ${worth:,.0f} of equity and ${cash:,.0f} of cash, so at least "
            f"${worth - cash:,.0f} of stock. The finale cap refused any order that would leave gross "
            f"exposure above ${MAX_GROSS:,.0f} unless it reduced a position, so every opening order was "
            f"refused. Reducing orders also had to leave at most 12 shares in the symbol.")


def plot(path: list[tuple[int, float]]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, line = "#0b0b0b", "#898781", "#2a78d6"
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=160, facecolor="#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    start = path[0][0]
    ax.plot([t - start for t, _ in path], [v / 1000 for _, v in path], color=line, lw=2)
    for tick, label in ((ECON_TICK, "Econ print: market +3.3%"), (TSLA_TICK, "TSLA earnings +8.4%, then halted")):
        ax.axvline(tick - start, color=muted, lw=1, ls=(0, (3, 3)))
        ax.text(tick - start + 40, 471.4, label, color=ink, fontsize=8)
    ax.set_title("trader_1 net worth in the finale: no orders sent, inherited longs only",
                 loc="left", fontsize=10, color=ink)
    ax.set_xlabel("Exchange ticks since we joined at 13:32 CT", fontsize=8, color=muted)
    ax.set_ylabel("Net worth, $ thousand", fontsize=8, color=muted)
    ax.tick_params(colors=muted, labelsize=8)
    ax.grid(axis="y", color="#e1e0d9", lw=0.8)
    ax.spines[:].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "phase5" / "finale_equity.png")


def main() -> None:
    paths = {seat: equity_from_console((LOGS / f"console_{seat}.log").read_text(), CLOSE_TICK)
             for seat in SEATS}
    trader = paths[SEATS[0]]
    week7 = ROOT / "phase4" / "session_w7_logs" / f"console_{SEATS[0]}.log"
    earlier = [p for p in equity_from_console(week7.read_text()) if W7_OPEN <= p[0] <= W7_CLOSE]
    table = {**{f"Finale, {s.removeprefix('butter_chicken_pasta_')}": p for s, p in paths.items()},
             "Week 7, trader_1": earlier}
    sections = [
        "# Finale evidence (Dec 3, 2026, 1:00 to 4:00 pm CT)", "",
        "Generated by `scripts/finale_evidence.py` from `phase5/logs`. Do not edit by hand.",
        "", "## What the seats did", "", *behaviour(), "", why_no_orders(),
        "", "## Result", "", "No orders were sent in the finale, so its rows are the inherited positions.",
        "In week 7 the bot sent only passive one-share flash orders.", "", *result(table), "",
        "The broker seat's console log has no leaderboard rows, so its equity path is missing.",
        "", "![trader_1 net worth](finale_equity.png)", "", *attribution(trader),
        "", "## News tape", "", *headlines()]
    (ROOT / "phase5" / "EVIDENCE.md").write_text("\n".join(sections) + "\n")
    plot(trader)


if __name__ == "__main__":
    main()
