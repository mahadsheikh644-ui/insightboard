"""The numbers on the dashboard, from the cleaned data (see load.py for its columns)."""

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def filter_data(df: pd.DataFrame, start: date, end: date, categories=None, regions=None) -> pd.DataFrame:
    keep = (df["date"].dt.date >= start) & (df["date"].dt.date <= end)
    if categories and "category" in df:
        keep &= df["category"].isin(categories)
    if regions and "region" in df:
        keep &= df["region"].isin(regions)
    return df[keep]


def previous_period(df: pd.DataFrame, start: date, end: date, **filters) -> pd.DataFrame:
    """The same number of days just before start, for "vs previous period"."""
    length = end - start
    return filter_data(df, start - length - timedelta(days=1), start - timedelta(days=1), **filters)


@dataclass
class Kpi:
    label: str
    value: float
    previous: float | None  # None when there is no earlier data to compare with

    @property
    def change(self) -> float | None:
        if not self.previous:
            return None
        return (self.value - self.previous) / self.previous * 100


def _totals(df: pd.DataFrame) -> dict:
    orders = df["order_id"].nunique()
    revenue = df["revenue"].sum()
    return {"Revenue": revenue, "Orders": orders,
            "Average order": revenue / orders if orders else 0.0,
            "Customers": df["customer"].nunique() if "customer" in df else None}


def kpis(current: pd.DataFrame, previous: pd.DataFrame) -> list[Kpi]:
    now, before = _totals(current), _totals(previous) if len(previous) else {}
    return [Kpi(label, value, before.get(label)) for label, value in now.items() if value is not None]


def revenue_over_time(df: pd.DataFrame, freq: str = "MS") -> pd.Series:
    """Revenue per day ("D"), week ("W-MON") or month ("MS"), with empty periods as 0."""
    series = df.set_index("date")["revenue"].resample(freq).sum()
    return series.rename("revenue")


def top(df: pd.DataFrame, column: str, n: int = 10) -> pd.DataFrame:
    """Biggest items of `column` by revenue, with their orders and share of revenue."""
    grouped = df.groupby(column).agg(revenue=("revenue", "sum"), orders=("order_id", "nunique"),
                                     units=("quantity", "sum"))
    grouped["share"] = grouped["revenue"] / grouped["revenue"].sum() * 100
    return grouped.sort_values("revenue", ascending=False).head(n)


def by_weekday(df: pd.DataFrame) -> pd.Series:
    """Average revenue on each weekday (averaged over the days in the data, not summed)."""
    daily = revenue_over_time(df, "D")
    result = daily.groupby(daily.index.day_of_week).mean().reindex(range(7), fill_value=0)
    result.index = WEEKDAYS
    return result


def new_vs_returning(df: pd.DataFrame, full: pd.DataFrame) -> pd.DataFrame:
    """Customers per month: new (first order ever that month) or returning. `full` is the
    unfiltered data, so "first order" means first ever, not first in the selected range."""
    first = full.groupby("customer")["date"].min().dt.to_period("M")
    monthly = df.assign(month=df["date"].dt.to_period("M"))[["month", "customer"]].drop_duplicates()
    monthly["kind"] = (monthly["customer"].map(first) == monthly["month"]).map(
        {True: "New", False: "Returning"})
    table = monthly.groupby(["month", "kind"]).size().unstack(fill_value=0)
    for kind in ("New", "Returning"):
        if kind not in table:
            table[kind] = 0
    table.index = table.index.to_timestamp()
    return table[["New", "Returning"]]


def money(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.1f}M"
    if abs(value) >= 10_000:
        return f"{value / 1_000:,.0f}K"
    return f"{value:,.0f}"


def insights(df: pd.DataFrame, full: pd.DataFrame) -> list[str]:
    """Short, plain findings for the selected data. Each one only appears when the data
    supports it."""
    found = []
    monthly = revenue_over_time(df, "MS")
    complete = _complete_months(monthly, df["date"].max())
    if len(complete) >= 2:
        best = complete.idxmax()
        found.append(f"Best month: {best:%B %Y}, with {money(complete.max())} in revenue.")
    if len(complete) >= 15:
        recent = complete.iloc[-3:].sum()
        year_ago = complete.iloc[-15:-12].sum()
        if year_ago:
            change = (recent - year_ago) / year_ago * 100
            word = "up" if change >= 0 else "down"
            found.append(f"The last 3 full months are {word} {abs(change):.0f}% on the same months a year earlier.")
    if "product" in df and df["product"].nunique() > 1:
        products = top(df, "product", 1)
        found.append(f"{products.index[0]} is the top product: {products['share'].iloc[0]:.0f}% of revenue.")
    if "customer" in df and df["customer"].nunique() >= 10:
        per_customer = df.groupby("customer")["revenue"].sum().sort_values(ascending=False)
        top_fifth = per_customer.head(max(1, len(per_customer) // 5)).sum() / per_customer.sum() * 100
        found.append(f"The top 20% of customers bring in {top_fifth:.0f}% of revenue.")
        repeat = (df.groupby("customer")["order_id"].nunique() > 1).mean() * 100
        found.append(f"{repeat:.0f}% of customers ordered more than once.")
    weekday = by_weekday(df)
    if weekday.max() > 0 and len(df["date"].dt.date.unique()) >= 14:
        lift = (weekday.max() / weekday.mean() - 1) * 100
        if lift >= 5:
            found.append(f"{_full_day(weekday.idxmax())} is the busiest day, {lift:.0f}% above an average day.")
    if "category" in df and df["category"].nunique() > 1 and len(complete) >= 6:
        growth = _fastest_growing(df, complete.index)
        if growth:
            found.append(growth)
    return found


def _complete_months(monthly: pd.Series, last_day) -> pd.Series:
    """Drop the last month if the data stops before its end (a half month looks like a fall)."""
    if len(monthly) and last_day < monthly.index[-1] + pd.offsets.MonthEnd(0):
        return monthly.iloc[:-1]
    return monthly


def _fastest_growing(df: pd.DataFrame, months: pd.DatetimeIndex) -> str | None:
    recent = df[(df["date"] >= months[-3]) & (df["date"] < months[-1] + pd.offsets.MonthBegin(1))]
    before = df[(df["date"] >= months[-6]) & (df["date"] < months[-3])]
    now, then = recent.groupby("category")["revenue"].sum(), before.groupby("category")["revenue"].sum()
    change = ((now - then) / then * 100).dropna()
    change = change[then.reindex(change.index) > 0]
    if change.empty:
        return None
    name, value = change.idxmax(), change.max()
    if value <= 0:
        return None
    return f"{name} grew fastest: up {value:.0f}% in the last 3 full months compared with the 3 before."


def _full_day(short: str) -> str:
    return {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday",
            "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}[short]
