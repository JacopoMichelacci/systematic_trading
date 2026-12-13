"""Positions and P&L of our seat from a local demo recording.

    python scripts/demo_positions.py [recording.jsonl]    (default: the newest)

Prints three moments: the first snapshot, the fullest book, and the last one.
"""

from __future__ import annotations

import json
import pathlib
import sys

SEAT = "butter_chicken_pasta_trader_1"
DEMOS = pathlib.Path(__file__).resolve().parent.parent / "logs" / "demo_sessions"


def snapshots(lines) -> list[dict]:
    """Every leaderboard row of our seat, oldest first, with its tick."""
    rows = []
    for line in lines:
        record = json.loads(line)
        if record["msg"].get("type") != "leaderboard":
            continue
        for group in record["msg"].values():
            for row in group if isinstance(group, list) else ():
                if isinstance(row, dict) and row.get("team_id") == SEAT and "positions" in row:
                    rows.append({**row, "tick": record["tick"]})
    return rows


def shares(row: dict) -> int:
    return sum(abs(quantity) for quantity in row["positions"].values())


def main() -> None:
    recordings = sorted(DEMOS.glob("session_*.jsonl"))
    if len(sys.argv) < 2 and not recordings:
        sys.exit("No recording yet. Run scripts/demo_local.py first.")
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else recordings[-1]
    with path.open() as lines:
        rows = snapshots(lines)
    if not rows:
        sys.exit(f"{SEAT} is not in {path}")
    print(path.name)
    for name, row in (("first", rows[0]), ("fullest", max(rows, key=shares)), ("last", rows[-1])):
        held = " ".join(f"{symbol}:{quantity}" for symbol, quantity
                        in row["positions"].items() if quantity) or "flat"
        print(f"{name:8} tick {row['tick']:4}  net worth ${row['net_worth']:>12,.2f}  "
              f"realized P&L ${row['realized_pnl']:>10,.2f}  {shares(row):4} shares  {held}")


if __name__ == "__main__":
    main()
