"""Sample data so the app runs without a database connection.

AA rows are real values copied from Staging.Massive_ticker_aggs_api.
SIM_UP and SIM_DOWN are SIMULATED tickers built to show a LONG and a SHORT signal.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

AA_ROWS = [  # (date, open, adjusted_close)
    ("2026-12-14", 34.93, 34.86), ("2026-12-11", 35.50, 35.73), ("2026-12-10", 36.20, 34.96),
    ("2026-12-09", 36.17, 36.49), ("2026-12-08", 36.51, 35.68), ("2026-12-07", 36.69, 36.15),
    ("2026-12-04", 36.28, 37.18), ("2026-12-03", 37.38, 36.92), ("2026-12-02", 38.09, 37.00),
    ("2026-12-01", 36.98, 37.58), ("2026-11-30", 36.30, 36.47), ("2026-11-27", 36.44, 36.28),
    ("2026-11-25", 33.19, 35.07), ("2026-11-24", 34.26, 34.19), ("2026-11-23", 35.5125, 35.39),
    ("2026-11-20", 34.74, 33.42), ("2026-11-19", 36.45, 35.26), ("2026-11-18", 36.54, 36.37),
    ("2026-11-17", 38.27, 37.27), ("2026-11-16", 39.25, 38.66), ("2026-11-13", 40.44, 39.74),
]

SIMULATED = {"SIM_UP", "SIM_DOWN"}


def _business_days(end: date, n: int) -> list[date]:
    days, d = [], end
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return list(reversed(days))  # oldest first


def _simulated(direction: int, n: int = 45, end: date = date(2026, 12, 14)) -> list[tuple[str, float, float]]:
    """Steady trend with small wiggles and opening gaps on a few days."""
    gap_days = {n - 1, n - 9, n - 20}
    rows, prev_close = [], 50.0
    for k, d in enumerate(_business_days(end, n)):
        base = 50 + direction * 0.15 * k + 0.12 * math.sin(k * 1.7)
        open_ = prev_close * (1 + direction * 0.03) if k in gap_days else base
        close = open_ + direction * 0.05
        rows.append((d.isoformat(), round(open_, 4), round(close, 4)))
        prev_close = close
    return list(reversed(rows))  # newest first


def all_rows() -> dict[str, list[tuple[str, float, float]]]:
    return {"AA": AA_ROWS, "SIM_UP": _simulated(+1), "SIM_DOWN": _simulated(-1)}
