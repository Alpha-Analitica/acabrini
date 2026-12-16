"""Backend: a small JSON API plus the web page, using only the Python standard library.

GET  /                      web page
GET  /api/info              mode (demo or sqlserver) and tickers
GET  /api/history?ticker=   one evaluation per date that has 15 days of history
GET  /api/evaluate?ticker=&as_of=&threshold=
GET  /api/positions
POST /api/positions         {"ticker", "as_of", "threshold"}
"""

from __future__ import annotations

import json
import traceback
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlparse

from . import demo_data
from .sources import make_source
from .strategy import Signal, StrategyParams, evaluate

WEB_DIR = Path(__file__).parent / "web"
FAR_FUTURE = date(9999, 12, 31)
HISTORY_DAYS = 120


def signal_json(s: Signal, bars=None) -> dict:
    out = {
        "ticker": s.ticker, "signal_date": s.signal_date.isoformat(),
        "today_open": s.today_open, "prev_adjusted_close": s.prev_adjusted_close,
        "gap_pct": s.gap_pct, "window_averages": list(s.window_averages),
        "trend": s.trend.value, "action": s.side.value if s.side else "NO TRADE",
        "quantity": s.quantity, "reason": s.reason,
    }
    if bars is not None:
        out["bars"] = [{"date": b.eval_date.isoformat(), "open": b.open,
                        "adjusted_close": b.adjusted_close} for b in bars]
    return out


class App:
    def __init__(self, demo: bool = False) -> None:
        self.source = make_source(force_demo=demo)
        self.lock = Lock()

    def params(self, q) -> StrategyParams:
        return StrategyParams(gap_threshold=float(q.get("threshold", ["0.02"])[0]))

    def evaluate(self, ticker: str, as_of: date, params: StrategyParams):
        bars = self.source.bars(ticker, as_of, params.min_bars)
        return evaluate(ticker, bars, params), bars

    def info(self, q):
        return {"mode": self.source.mode, "label": self.source.label,
                "tickers": self.source.tickers(), "simulated": sorted(demo_data.SIMULATED)
                if self.source.mode == "demo" else []}

    def history(self, q):
        ticker, p = q["ticker"][0].upper(), self.params(q)
        bars = self.source.bars(ticker, FAR_FUTURE, HISTORY_DAYS)
        return [signal_json(evaluate(ticker, bars[i:i + p.min_bars], p))
                for i in range(len(bars) - p.min_bars + 1)]

    def get_evaluate(self, q):
        ticker, p = q["ticker"][0].upper(), self.params(q)
        as_of = date.fromisoformat(q["as_of"][0]) if q.get("as_of") else FAR_FUTURE
        s, bars = self.evaluate(ticker, as_of, p)
        return signal_json(s, bars)

    def post_position(self, body):
        p = StrategyParams(gap_threshold=float(body.get("threshold", 0.02)))
        s, _ = self.evaluate(body["ticker"].upper(), date.fromisoformat(body["as_of"]), p)
        if not s.is_trade:
            return {"recorded": False, "message": "No trade on this date, nothing recorded."}
        new = self.source.record(s)
        return {"recorded": new, "message": "Position recorded." if new else "Already recorded for this date."}


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _send(self, status: int, payload, ctype="application/json"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _run(self, fn, *args):
            try:
                with app.lock:
                    self._send(200, fn(*args))
            except (KeyError, ValueError) as exc:
                self._send(400, {"error": str(exc)})
            except Exception as exc:  # database down, bad credentials, ...
                traceback.print_exc()
                self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_GET(self):
            url = urlparse(self.path)
            q = parse_qs(url.query)
            routes = {"/api/info": app.info, "/api/history": app.history,
                      "/api/evaluate": app.get_evaluate,
                      "/api/positions": lambda _q: app.source.positions()}
            if url.path in ("/", "/index.html"):
                self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/chart.umd.js":  # bundled so the page works without a CDN
                self._send(200, (WEB_DIR / "chart.umd.js").read_bytes(), "text/javascript")
            elif url.path in routes:
                self._run(routes[url.path], q)
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if urlparse(self.path).path != "/api/positions":
                return self._send(404, {"error": "not found"})
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            self._run(app.post_position, body)

    return Handler


def check_connection(app: App) -> None:
    """Fail early with a readable message if the database cannot be reached."""
    if app.source.mode != "sqlserver":
        return
    from . import db
    try:
        with db.connect() as c:
            c.cursor().execute("SELECT TOP (1) ticker FROM [Staging].[Massive_ticker_aggs_api]").fetchone()
        print(f"Database OK  ({app.source.label}; settings from {app.source.origin})")
    except Exception as exc:  # show the reason, keep the server up so the page can show it too
        print(f"WARNING: could not query the database: {type(exc).__name__}: {exc}")
        print("Tip: run with --demo to try the app with sample data.")


def serve(host: str = "127.0.0.1", port: int = 8050, demo: bool = False) -> tuple[ThreadingHTTPServer, int]:
    app = App(demo=demo)
    check_connection(app)
    for candidate in range(port, port + 20):  # skip ports already in use (AA_Backend uses 8000)
        try:
            httpd = ThreadingHTTPServer((host, candidate), make_handler(app))
            break
        except OSError:
            continue
    else:
        raise OSError(f"No free port between {port} and {port + 19}")
    print(f"Gap + Weekly Trend running at http://{host}:{candidate}  [{app.source.label}]")
    print("Press Ctrl+C to stop.")
    return httpd, candidate
