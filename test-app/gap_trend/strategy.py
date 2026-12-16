"""Core signal logic for the Gap + Weekly Trend strategy.

This module is pure Python with no database dependency so it can be unit
tested and reused (live runs, backtests, notebooks).

Rules
-----
1. Take the most recent daily bars for a ticker (newest first).
2. Gap = today's open / yesterday's adjusted close - 1.
3. Split the last 15 trading days (today included) into three
   non-overlapping 5-day windows and average the OPEN price of each:
       W1 = days 1-5   (most recent)
       W2 = days 6-10
       W3 = days 11-15 (oldest)
4. Trend is UP   when W1 > W2 > W3
   Trend is DOWN when W1 < W2 < W3
   Otherwise there is no clear trend.
5. Gap up   >= threshold AND trend UP   -> LONG  (buy 100 shares)
   Gap down >= threshold AND trend DOWN -> SHORT (sell short 100 shares)
   Anything else                        -> no trade
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from statistics import fmean
from typing import Optional, Sequence


class Trend(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    NONE = "NONE"


class Side(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


@dataclass(frozen=True)
class DailyBar:
    eval_date: date
    open: float
    adjusted_close: float


@dataclass(frozen=True)
class StrategyParams:
    gap_threshold: float = 0.02  # 2% (client changed it from 3%)
    window_size: int = 5         # trading days per window
    num_windows: int = 3         # 5, 10 and 15 days back
    quantity: int = 100          # shares per position

    def __post_init__(self) -> None:
        if self.gap_threshold <= 0:
            raise ValueError("gap_threshold must be positive")
        if self.window_size < 1 or self.num_windows < 2:
            raise ValueError("need window_size >= 1 and num_windows >= 2")
        if self.quantity < 1:
            raise ValueError("quantity must be >= 1")

    @property
    def min_bars(self) -> int:
        # At least 2 bars are needed for "yesterday".
        return max(2, self.window_size * self.num_windows)


@dataclass(frozen=True)
class Signal:
    ticker: str
    signal_date: date
    today_open: float
    prev_adjusted_close: float
    gap_pct: float
    window_averages: tuple[float, ...]  # newest window first
    trend: Trend
    side: Optional[Side]
    quantity: int
    reason: str

    @property
    def is_trade(self) -> bool:
        return self.side is not None


def window_averages(bars: Sequence[DailyBar], window_size: int, num_windows: int) -> tuple[float, ...]:
    """Average open price of consecutive, non-overlapping windows (newest first)."""
    return tuple(
        fmean(b.open for b in bars[i * window_size:(i + 1) * window_size])
        for i in range(num_windows)
    )


def classify_trend(averages: Sequence[float]) -> Trend:
    """UP if every window is strictly above the older one, DOWN if strictly below."""
    pairs = list(zip(averages, averages[1:]))  # (newer, older)
    if all(newer > older for newer, older in pairs):
        return Trend.UP
    if all(newer < older for newer, older in pairs):
        return Trend.DOWN
    return Trend.NONE


def evaluate(ticker: str, bars: Sequence[DailyBar], params: StrategyParams = StrategyParams()) -> Signal:
    """Evaluate the strategy on bars sorted NEWEST FIRST (bars[0] is today)."""
    if len(bars) < params.min_bars:
        raise ValueError(
            f"{ticker}: need at least {params.min_bars} daily bars, got {len(bars)}"
        )
    if any(a.eval_date <= b.eval_date for a, b in zip(bars, bars[1:])):
        raise ValueError(f"{ticker}: bars must be sorted newest first with unique dates")

    today, yesterday = bars[0], bars[1]
    if yesterday.adjusted_close <= 0:
        raise ValueError(f"{ticker}: invalid adjusted close on {yesterday.eval_date}")

    gap = today.open / yesterday.adjusted_close - 1
    averages = window_averages(bars, params.window_size, params.num_windows)
    trend = classify_trend(averages)

    side: Optional[Side] = None
    if gap >= params.gap_threshold and trend is Trend.UP:
        side = Side.LONG
        reason = "Gap up and weekly averages rising"
    elif gap <= -params.gap_threshold and trend is Trend.DOWN:
        side = Side.SHORT
        reason = "Gap down and weekly averages falling"
    elif abs(gap) < params.gap_threshold:
        reason = f"Gap {gap:+.2%} is inside the ±{params.gap_threshold:.0%} threshold"
    else:
        direction = "up" if gap > 0 else "down"
        reason = f"Gap {direction} {gap:+.2%} but trend is {trend.value}"

    return Signal(
        ticker=ticker,
        signal_date=today.eval_date,
        today_open=today.open,
        prev_adjusted_close=yesterday.adjusted_close,
        gap_pct=gap,
        window_averages=averages,
        trend=trend,
        side=side,
        quantity=params.quantity if side else 0,
        reason=reason,
    )
