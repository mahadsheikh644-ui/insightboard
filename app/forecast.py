"""Forecasting monthly revenue with exponential smoothing (Holt-Winters).

- 24+ full months: trend and yearly seasonality (busy and quiet months repeat each year)
- 6 to 23 months: trend only, damped so it doesn't run away
- fewer: no forecast; there isn't enough history to say anything honest

The forecast also reports how wrong the same method was on the last known months
(a backtest), so the user can judge how much to trust it.
"""

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

MIN_MONTHS = 6
SEASONAL_MONTHS = 24
Z80 = 1.2816  # 80% of outcomes fall within this many standard deviations


@dataclass
class Forecast:
    history: pd.Series    # monthly revenue used for fitting
    expected: pd.Series   # forecast for the next months
    low: pd.Series        # 80% range
    high: pd.Series
    method: str
    backtest_error: float | None  # average % error on the last known months


def complete_months(daily: pd.Series) -> pd.Series:
    """Monthly totals from daily revenue, leaving out a month the data doesn't cover fully."""
    monthly = daily.resample("MS").sum()
    first, last = daily.index.min(), daily.index.max()
    if len(monthly) and first > monthly.index[0]:
        monthly = monthly.iloc[1:]
    if len(monthly) and last < monthly.index[-1] + pd.offsets.MonthEnd(0):
        monthly = monthly.iloc[:-1]
    return monthly


def _fit(series: pd.Series):
    seasonal = len(series) >= SEASONAL_MONTHS
    model = ExponentialSmoothing(
        series.astype(float), trend="add", damped_trend=not seasonal,
        seasonal="mul" if seasonal and (series > 0).all() else ("add" if seasonal else None),
        seasonal_periods=12 if seasonal else None, initialization_method="estimated")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # statsmodels warns about convergence on short series
        return model.fit(), "Trend and yearly seasonality" if seasonal else "Trend (not enough history for seasons)"


def forecast(monthly: pd.Series, months: int = 3) -> Forecast | None:
    monthly = monthly.asfreq("MS").fillna(0)
    if len(monthly) < MIN_MONTHS:
        return None
    fitted, method = _fit(monthly)
    expected = fitted.forecast(months).clip(lower=0)
    # How far off the model is: its misses on past months, or on the held-back months of the
    # backtest when those were bigger (in-sample misses alone make the range look too sure).
    spread = float(np.std(monthly - fitted.fittedvalues, ddof=1))
    test = backtest(monthly, months)
    if test is not None:
        spread = max(spread, test[1])
    steps = np.sqrt(np.arange(1, months + 1))  # uncertainty grows the further ahead
    low = (expected - Z80 * spread * steps).clip(lower=0)
    high = expected + Z80 * spread * steps
    return Forecast(monthly, expected, low, high, method, None if test is None else test[0])


def backtest(monthly: pd.Series, months: int = 3) -> tuple[float, float] | None:
    """Fit without the last `months` and forecast them. Returns the mean absolute % error
    and the root mean squared error (in money)."""
    train, actual = monthly.iloc[:-months], monthly.iloc[-months:].to_numpy()
    if len(train) < MIN_MONTHS or (actual <= 0).any():
        return None
    fitted, _ = _fit(train)
    errors = fitted.forecast(months).to_numpy() - actual
    return float(np.mean(np.abs(errors) / actual) * 100), float(np.sqrt(np.mean(errors ** 2)))
