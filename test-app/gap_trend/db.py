"""SQL Server access: read daily bars and record positions."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from typing import Optional

from . import config
from .strategy import DailyBar, Signal

STRATEGY_NAME = "GAP_TREND_5x3"

# One row per trading day: if a date was loaded more than once, keep the
# most recently updated row.
BARS_SQL = """
WITH ranked AS (
    SELECT AA_Eval_Date,
           [open],
           adjusted_close,
           ROW_NUMBER() OVER (
               PARTITION BY AA_Eval_Date
               ORDER BY OPS_Row_Updated_TmStamp DESC, OPS_File_Row DESC
           ) AS rn
    FROM   [Staging].[Massive_ticker_aggs_api]
    WHERE  ticker = ?
      AND  AA_Eval_Date <= ?
)
SELECT TOP (?) AA_Eval_Date, [open], adjusted_close
FROM   ranked
WHERE  rn = 1
ORDER  BY AA_Eval_Date DESC;
"""

INSERT_POSITION_SQL = """
IF NOT EXISTS (
    SELECT 1 FROM dbo.Strategy_Positions
    WHERE Strategy_Name = ? AND Ticker = ? AND Signal_Date = ?
)
INSERT INTO dbo.Strategy_Positions (
    Strategy_Name, Ticker, Signal_Date, Side, Quantity, Entry_Price,
    Prev_Adjusted_Close, Gap_Pct, Avg_Open_W1, Avg_Open_W2, Avg_Open_W3
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
"""


POSITIONS_TABLE_EXISTS_SQL = "SELECT OBJECT_ID(N'dbo.Strategy_Positions', N'U')"


@contextmanager
def connect(conn_str: Optional[str] = None):
    """Open a pyodbc connection and always close it afterwards."""
    import pyodbc  # imported here so the strategy can be tested without ODBC

    conn_str = conn_str or config.connection_string()
    if not conn_str:
        raise RuntimeError("No database settings found (see README, 'Database connection').")
    conn = pyodbc.connect(conn_str, timeout=15)
    try:
        yield conn
    finally:
        conn.close()


def positions_table_exists(conn) -> bool:
    return conn.cursor().execute(POSITIONS_TABLE_EXISTS_SQL).fetchone()[0] is not None


def fetch_bars(conn, ticker: str, as_of: date, lookback: int = 30) -> list[DailyBar]:
    """Last `lookback` trading days up to `as_of`, newest first."""
    cur = conn.cursor()
    rows = cur.execute(BARS_SQL, ticker, as_of, lookback).fetchall()
    return [
        DailyBar(eval_date=_as_date(r[0]), open=float(r[1]), adjusted_close=float(r[2]))
        for r in rows
    ]


def record_position(conn, signal: Signal) -> bool:
    """Insert the position. Returns False if it was already recorded."""
    if not signal.is_trade:
        return False
    w = signal.window_averages
    cur = conn.cursor()
    cur.execute(
        INSERT_POSITION_SQL,
        STRATEGY_NAME, signal.ticker, signal.signal_date,
        STRATEGY_NAME, signal.ticker, signal.signal_date,
        signal.side.value, signal.quantity, signal.today_open,
        signal.prev_adjusted_close, round(signal.gap_pct, 6),
        round(w[0], 6), round(w[1], 6), round(w[2], 6),
    )
    inserted = cur.rowcount == 1
    conn.commit()
    return inserted


def _as_date(value) -> date:
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return value.date() if hasattr(value, "date") and callable(value.date) else value
