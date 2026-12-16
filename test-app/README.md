# Gap + Weekly Trend Strategy

A small web app for Alpha Analitica that evaluates a daily trading rule on the data in
`AnaliticaDev.Staging.Massive_ticker_aggs_api`: an opening gap confirmed by the weekly trend.
Built with Claude.

## Run it

From this folder (`test-app` in the `Alpha-Analitica/acabrini` repository):
**Windows:** double-click `run.bat`. **macOS/Linux:** `./run.sh`.

The first run creates a local Python environment and installs `pyodbc`. Then the server starts
and the browser opens at `http://127.0.0.1:8050`. Close the console window to stop it.

* `run.bat --demo` runs with sample data, no database needed.
* Requires Python 3.10+ and the Microsoft "ODBC Driver 18 for SQL Server" (the same driver AA_Backend uses).

## The rule

1. Take the last trading days of a ticker, one row per `AA_Eval_Date` (latest load wins).
2. **Gap** = today's `open` / yesterday's `adjusted_close` - 1.
3. **Weekly trend** from the average `open` of three non-overlapping 5-day windows:
   W1 = days 1-5 (includes today), W2 = days 6-10, W3 = days 11-15.
   UP when W3 < W2 < W1, DOWN when W3 > W2 > W1.
4. **Decision**

   | Gap               | Trend | Action          |
   |-------------------|-------|-----------------|
   | >= +2% (gap up)   | UP    | LONG 100 shares |
   | <= -2% (gap down) | DOWN  | SHORT 100 shares|
   | anything else     | -     | no trade        |

Entry price is today's open. Threshold, window size, number of windows and quantity are parameters.

## How it is built

```
Browser (gap_trend/web/index.html)          HTML + JavaScript + Chart.js
        |  fetch /api/...
        v
Backend (gap_trend/server.py)               Python standard-library HTTP server, JSON API
        |  strategy.py: the rule (pure Python, unit tested)
        v
Database access (gap_trend/db.py)           pyodbc + ODBC Driver 18
        |
        v
SQL Server AnaliticaDev (AWS RDS)           reads  Staging.Massive_ticker_aggs_api
                                            writes dbo.Strategy_Positions
```

| Endpoint | What it returns |
|---|---|
| `GET /api/info` | data source and ticker list |
| `GET /api/evaluate?ticker=AA&as_of=2026-12-14&threshold=0.02` | the decision plus the 15 bars used |
| `GET /api/history?ticker=AA&threshold=0.02` | one decision per date with enough history |
| `GET /api/positions` | recorded positions |
| `POST /api/positions` `{"ticker","as_of","threshold"}` | records the position if that date is a trade |

## Database connection

No credentials live in this project. At start-up `gap_trend/config.py` looks, in order, for:

1. `ANALITICA_CONN_STR` (a full ODBC connection string) in the environment or this folder's `.env`,
2. `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASS` in the environment or this folder's `.env`,
3. AA_Backend's own service connection, `<APP_ENV>_srvc_conn` in
   `AA_Backend/FastAPI/classes/cConnection.py` (the file is read, not executed),
4. `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASS` in `AA_Backend/.env`.

`AA_Backend` is looked up next to this app and next to each of its parent folders, so a clone of
this repository placed beside AA_Backend (for example both inside `Conformity360`) works as is.
Set `AA_BACKEND_DIR` if AA_Backend is somewhere else. If nothing is found, the app runs on demo data.

Reading signals needs no changes to the database. Recording positions needs the table, created once with
`sql/01_create_strategy_positions.sql`.

## Other ways to run the same rule

* Command line: `python -m gap_trend --ticker AA ORCL --dry-run`
* Pure SQL: `EXEC dbo.usp_Run_Gap_Trend_Strategy @Ticker = 'AA';` (create it with `sql/02_usp_run_gap_trend_strategy.sql`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Not included yet

Intraday monitoring of spot prices and closing a position at a profit target. `dbo.Strategy_Positions`
already has `Status`, `Exit_Price` and `Exit_TmStamp` for that step.

This is a research tool: positions are rows in a table, not orders sent to a broker.
