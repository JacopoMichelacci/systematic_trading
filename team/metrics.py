"""Risk-adjusted numbers for one equity path, plus the maker/taker fee split."""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable, Sequence

from exchange.scoring import max_drawdown, returns, score_equity
from shared.orderbook import Trade

# The venue snapshots equity once per 60 ticks for the season score.
SNAPSHOT_TICKS = 60


def snapshots(equity: Sequence[float], every: int = SNAPSHOT_TICKS) -> list[float]:
    """Every `every`-th point, always ending on the last one."""
    points = list(equity[::every])
    if equity and (len(equity) - 1) % every:
        points.append(equity[-1])
    return points


def fee_split(fills: Iterable[Trade], team_id: str) -> dict[str, float]:
    """Taker fees paid, maker fees paid, and traded notional of one team.

    The simulator charges each side half of the fee and pays no rebate, so a
    passive fill still costs its half there (maker_fees); it is never income.
    """
    out = {"taker_fees": 0.0, "maker_fees": 0.0, "notional": 0.0}
    for trade in fills:
        taker = trade.buyer_id if trade.aggressor == "buy" else trade.seller_id
        out["taker_fees" if taker == team_id else "maker_fees"] += trade.fee / 2
        out["notional"] += trade.price * trade.quantity
    return out


def risk_table(equity: Sequence[float], every: int = SNAPSHOT_TICKS) -> dict[str, float]:
    """Return, volatility, Sharpe-like ratio, drawdown and the season score.

    Volatility and the ratio are per snapshot interval and not annualised.
    Drawdown uses every point, so a dip between two snapshots still counts.
    """
    points = snapshots(equity, every)
    period = returns(points)
    vol = statistics.pstdev(period) if len(period) > 1 else 0.0
    mean = statistics.fmean(period) if period else 0.0
    return {
        "total_return": equity[-1] / equity[0] - 1.0,
        "vol": vol,
        "sharpe_like": mean / vol if vol > 0 else 0.0,
        "max_drawdown": max_drawdown(equity),
        "season_score": score_equity(points)["risk_adjusted"],
        "snapshots": len(points),
    }


_LEADERBOARD = re.compile(r"Tick\s+(\d+)\s+rank=\S+\s+net_worth=\$([\d,]+\.\d+)")


def equity_from_console(text: str, last_tick: float = math.inf) -> list[tuple[int, float]]:
    """(exchange tick, net worth) pairs from a seat's console log."""
    return [(int(tick), float(value.replace(",", "")))
            for tick, value in _LEADERBOARD.findall(text) if int(tick) <= last_tick]
