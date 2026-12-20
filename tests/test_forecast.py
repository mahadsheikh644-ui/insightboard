import numpy as np
import pandas as pd

from app import metrics
from app.forecast import MIN_MONTHS, backtest, complete_months, forecast


def seasonal_months(count: int) -> pd.Series:
    index = pd.date_range("2023-01-01", periods=count, freq="MS")
    trend = 100_000 + 2_000 * np.arange(count)
    season = np.where(index.month == 12, 1.5, 1.0)
    return pd.Series(trend * season, index=index)


def test_complete_months_drops_partial_first_and_last_month():
    days = pd.Series(1.0, index=pd.date_range("2026-01-15", "2026-04-10"))
    assert complete_months(days).index.strftime("%Y-%m").tolist() == ["2026-02", "2026-03"]


def test_no_forecast_with_too_little_history():
    assert forecast(seasonal_months(MIN_MONTHS - 1)) is None


def test_short_history_uses_trend_only():
    result = forecast(seasonal_months(10))
    assert result.method.startswith("Trend (")
    assert len(result.expected) == 3


def test_two_years_learn_the_yearly_pattern():
    history = seasonal_months(35)  # Jan 2023 .. Nov 2025, so the next month is December
    result = forecast(history)
    assert result.method == "Trend and yearly seasonality"
    december, january = result.expected.iloc[0], result.expected.iloc[1]
    assert december > january * 1.3  # it expects the December peak, then the drop
    assert result.expected.index[0] == pd.Timestamp("2025-12-01")


def test_range_contains_the_forecast_and_widens():
    result = forecast(seasonal_months(30) * np.random.default_rng(0).normal(1, 0.05, 30))
    assert (result.low <= result.expected).all() and (result.expected <= result.high).all()
    widths = (result.high - result.low).to_numpy()
    assert widths[0] < widths[-1]
    assert (result.low >= 0).all()


def test_backtest_reports_error_on_held_back_months():
    percent, rmse = backtest(seasonal_months(30))
    assert 0 <= percent < 10 and rmse >= 0
    assert backtest(seasonal_months(8)) is None  # not enough left to learn from


def test_forecast_on_order_data(sales):
    monthly = complete_months(metrics.revenue_over_time(sales, "D"))
    result = forecast(monthly)
    assert result.backtest_error is not None
    assert (result.expected > 0).all()
