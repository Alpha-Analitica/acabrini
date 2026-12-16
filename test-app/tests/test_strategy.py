from datetime import date, timedelta

import pytest

from gap_trend.strategy import (
    DailyBar, Side, StrategyParams, Trend, classify_trend, evaluate, window_averages,
)

# Real AA rows from Staging.Massive_ticker_aggs_api (newest first).
AA_BARS = [
    DailyBar(date(2026, 12, 14), 34.930000, 34.860000),
    DailyBar(date(2026, 12, 11), 35.500000, 35.730000),
    DailyBar(date(2026, 12, 10), 36.200000, 34.960000),
    DailyBar(date(2026, 12, 9), 36.170000, 36.490000),
    DailyBar(date(2026, 12, 8), 36.510000, 35.680000),
    DailyBar(date(2026, 12, 7), 36.690000, 36.150000),
    DailyBar(date(2026, 12, 4), 36.280000, 37.180000),
    DailyBar(date(2026, 12, 3), 37.380000, 36.920000),
    DailyBar(date(2026, 12, 2), 38.090000, 37.000000),
    DailyBar(date(2026, 12, 1), 36.980000, 37.580000),
    DailyBar(date(2026, 11, 30), 36.300000, 36.470000),
    DailyBar(date(2026, 11, 27), 36.440000, 36.280000),
    DailyBar(date(2026, 11, 25), 33.190000, 35.070000),
    DailyBar(date(2026, 11, 24), 34.260000, 34.190000),
    DailyBar(date(2026, 11, 23), 35.512500, 35.390000),
]


def make_bars(opens, prev_close, start=date(2026, 12, 14)):
    """Build newest-first bars from a list of opens; only bar[1]'s close matters."""
    bars = []
    for i, o in enumerate(opens):
        close = prev_close if i == 1 else o
        bars.append(DailyBar(start - timedelta(days=i), o, close))
    return bars


def test_aa_real_data_gap_down_but_no_clean_downtrend():
    s = evaluate("AA", AA_BARS)
    assert s.gap_pct == pytest.approx(34.93 / 35.73 - 1)       # about -2.24%
    assert s.window_averages == pytest.approx((35.862, 37.084, 35.1405))
    assert s.trend is Trend.NONE
    assert s.side is None and s.quantity == 0


def test_long_on_gap_up_and_rising_weeks():
    opens = [103] * 5 + [101] * 5 + [99] * 5
    s = evaluate("XYZ", make_bars(opens, prev_close=100))      # gap +3%
    assert s.trend is Trend.UP
    assert s.side is Side.LONG and s.quantity == 100


def test_short_on_gap_down_and_falling_weeks():
    opens = [97] * 5 + [99] * 5 + [101] * 5
    s = evaluate("XYZ", make_bars(opens, prev_close=100))      # gap -3%
    assert s.trend is Trend.DOWN
    assert s.side is Side.SHORT


def test_no_trade_when_gap_below_threshold():
    opens = [101.5] * 5 + [101] * 5 + [99] * 5
    s = evaluate("XYZ", make_bars(opens, prev_close=100))      # gap +1.5%
    assert s.trend is Trend.UP and s.side is None


def test_no_trade_when_gap_and_trend_disagree():
    opens = [103] * 5 + [104] * 5 + [105] * 5
    s = evaluate("XYZ", make_bars(opens, prev_close=100))      # gap up, trend down
    assert s.side is None


def test_threshold_is_configurable():
    opens = [102.5] * 5 + [101] * 5 + [99] * 5
    bars = make_bars(opens, prev_close=100)                    # gap +2.5%
    assert evaluate("XYZ", bars, StrategyParams(gap_threshold=0.02)).side is Side.LONG
    assert evaluate("XYZ", bars, StrategyParams(gap_threshold=0.03)).side is None


def test_trend_requires_strict_ordering():
    assert classify_trend([3, 2, 1]) is Trend.UP
    assert classify_trend([1, 2, 3]) is Trend.DOWN
    assert classify_trend([2, 2, 1]) is Trend.NONE


def test_window_averages():
    bars = make_bars(list(range(15, 0, -1)), prev_close=14)
    assert window_averages(bars, 5, 3) == (13, 8, 3)


def test_rejects_too_little_data():
    with pytest.raises(ValueError, match="at least 15"):
        evaluate("XYZ", AA_BARS[:10])


def test_rejects_unsorted_bars():
    with pytest.raises(ValueError, match="newest first"):
        evaluate("XYZ", list(reversed(AA_BARS)))
