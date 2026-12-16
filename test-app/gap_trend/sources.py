"""Where the bars come from and where positions go.

SqlServerSource : the real AnaliticaDev database (settings from config.py)
DemoSource      : an in-memory SQLite copy with sample data (no settings found, or --demo)
Both expose the same methods, so the web server does not care which one it gets.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from . import config, db, demo_data
from .strategy import DailyBar, Signal


class DemoSource:
    mode = "demo"
    label = "Demo data (no database connection)"

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.executescript(
            """
            CREATE TABLE massive_ticker_aggs_api (ticker TEXT, aa_eval_date TEXT, open REAL, adjusted_close REAL);
            CREATE TABLE strategy_positions (
                position_id INTEGER PRIMARY KEY, ticker TEXT, signal_date TEXT, side TEXT,
                quantity INTEGER, entry_price REAL, gap_pct REAL, status TEXT DEFAULT 'OPEN',
                created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE (ticker, signal_date));
            """
        )
        for ticker, rows in demo_data.all_rows().items():
            self.conn.executemany(
                "INSERT INTO massive_ticker_aggs_api VALUES (?, ?, ?, ?)",
                [(ticker, d, o, c) for d, o, c in rows],
            )

    def tickers(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT ticker FROM massive_ticker_aggs_api ORDER BY ticker")]

    def bars(self, ticker: str, as_of: date, limit: int) -> list[DailyBar]:
        rows = self.conn.execute(
            "SELECT aa_eval_date, open, adjusted_close FROM massive_ticker_aggs_api "
            "WHERE ticker = ? AND aa_eval_date <= ? ORDER BY aa_eval_date DESC LIMIT ?",
            (ticker, as_of.isoformat(), limit),
        ).fetchall()
        return [DailyBar(date.fromisoformat(d), o, c) for d, o, c in rows]

    def record(self, s: Signal) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO strategy_positions (ticker, signal_date, side, quantity, entry_price, gap_pct) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (s.ticker, s.signal_date.isoformat(), s.side.value, s.quantity, s.today_open, s.gap_pct),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def positions(self) -> dict:
        cur = self.conn.execute(
            "SELECT position_id, ticker, signal_date, side, quantity, entry_price, gap_pct, status, created "
            "FROM strategy_positions ORDER BY position_id DESC")
        cols = [c[0] for c in cur.description]
        return {"table_exists": True, "rows": [dict(zip(cols, r)) for r in cur.fetchall()]}


class SqlServerSource:
    mode = "sqlserver"

    def __init__(self, origin: str) -> None:
        self.label = f"Connected to {config.describe_target()} (SQL Server)"
        self.origin = origin

    def tickers(self) -> list[str]:
        with db.connect() as c:
            rows = c.cursor().execute(
                "SELECT DISTINCT ticker FROM [Staging].[Massive_ticker_aggs_api] ORDER BY ticker"
            ).fetchall()
        return [r[0] for r in rows]

    def bars(self, ticker: str, as_of: date, limit: int) -> list[DailyBar]:
        with db.connect() as c:
            return db.fetch_bars(c, ticker, as_of, limit)

    def record(self, s: Signal) -> bool:
        with db.connect() as c:
            if not db.positions_table_exists(c):
                raise ValueError("Table dbo.Strategy_Positions does not exist yet. "
                                 "Run sql/01_create_strategy_positions.sql once, then try again.")
            return db.record_position(c, s)

    def positions(self) -> dict:
        with db.connect() as c:
            if not db.positions_table_exists(c):
                return {"table_exists": False, "rows": []}
            cur = c.cursor().execute(
                "SELECT TOP (200) Position_Id AS position_id, Ticker AS ticker, Signal_Date AS signal_date, "
                "Side AS side, Quantity AS quantity, Entry_Price AS entry_price, Gap_Pct AS gap_pct, "
                "Status AS status, Created_TmStamp AS created FROM dbo.Strategy_Positions ORDER BY Position_Id DESC")
            cols = [col[0] for col in cur.description]
            return {"table_exists": True, "rows": [{k: _plain(v) for k, v in zip(cols, r)} for r in cur.fetchall()]}


def _plain(v):
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if v.__class__.__name__ == "Decimal":
        return float(v)
    return v


def make_source(force_demo: bool = False):
    origin = None if force_demo else config.load_environment()
    return SqlServerSource(origin) if origin and config.connection_string() else DemoSource()
