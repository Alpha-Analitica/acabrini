"""Command line entry point.

    python -m gap_trend --ticker AA
    python -m gap_trend --ticker AA ORCL --as-of 2026-12-14 --dry-run
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date

from . import config, db
from .strategy import Signal, StrategyParams, evaluate

log = logging.getLogger("gap_trend")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Gap + weekly trend strategy")
    p.add_argument("--ticker", nargs="+", required=True, help="One or more tickers, e.g. AA ORCL")
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today(),
                   help="Evaluation date YYYY-MM-DD (default: today)")
    p.add_argument("--gap-threshold", type=float, default=0.02, help="Gap threshold, 0.02 = 2%%")
    p.add_argument("--quantity", type=int, default=100, help="Shares per position")
    p.add_argument("--lookback", type=int, default=30, help="Trading days to load")
    p.add_argument("--dry-run", action="store_true", help="Evaluate only, do not record positions")
    return p.parse_args(argv)


def format_signal(s: Signal) -> str:
    w1, w2, w3 = s.window_averages[:3]
    action = f"{s.side.value} {s.quantity} @ {s.today_open:.4f}" if s.is_trade else "NO TRADE"
    return (
        f"[{s.ticker}] {s.signal_date}  open={s.today_open:.4f}  prev_adj_close={s.prev_adjusted_close:.4f}  "
        f"gap={s.gap_pct:+.2%}\n"
        f"    avg open  days 1-5={w1:.4f}  days 6-10={w2:.4f}  days 11-15={w3:.4f}  trend={s.trend.value}\n"
        f"    -> {action}  ({s.reason})"
    )


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(argv)
    config.load_environment()
    params = StrategyParams(gap_threshold=args.gap_threshold, quantity=args.quantity)
    if args.lookback < params.min_bars:
        log.error("--lookback must be at least %d", params.min_bars)
        return 2

    exit_code = 0
    with db.connect() as conn:
        for ticker in (t.upper() for t in args.ticker):
            try:
                bars = db.fetch_bars(conn, ticker, args.as_of, args.lookback)
                signal = evaluate(ticker, bars, params)
            except ValueError as exc:
                log.warning("%s", exc)
                exit_code = 1
                continue

            print(format_signal(signal))
            if signal.is_trade and not args.dry_run:
                if db.record_position(conn, signal):
                    log.info("%s: position recorded", ticker)
                else:
                    log.info("%s: position already recorded for %s", ticker, signal.signal_date)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
