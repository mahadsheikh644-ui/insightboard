from datetime import date

import pandas as pd
import pytest

from app import metrics


def small():
    return pd.DataFrame({
        "date": pd.to_datetime(["2026-01-05", "2026-01-05", "2026-01-12", "2026-02-02", "2026-02-03"]),
        "order_id": ["1", "1", "2", "3", "4"],
        "revenue": [100.0, 50.0, 200.0, 300.0, 100.0],
        "quantity": [1.0, 2.0, 1.0, 3.0, 1.0],
        "product": ["A", "B", "A", "C", "A"],
        "category": ["X", "Y", "X", "X", "Y"],
        "customer": ["ann", "ann", "bob", "ann", "cat"],
        "region": ["N", "N", "S", "S", "N"],
    })


def test_filter_by_dates_categories_and_regions():
    df = small()
    assert len(metrics.filter_data(df, date(2026, 1, 1), date(2026, 1, 31))) == 3
    assert len(metrics.filter_data(df, date(2026, 1, 1), date(2026, 12, 31), categories=["Y"])) == 2
    assert len(metrics.filter_data(df, date(2026, 1, 1), date(2026, 12, 31), regions=["S"], categories=["X"])) == 2


def test_previous_period_has_the_same_length():
    df = small()
    before = metrics.previous_period(df, date(2026, 2, 1), date(2026, 2, 28))
    # Feb 1-28 is 28 days, so the previous period is Jan 4-31.
    assert before["date"].min() == pd.Timestamp("2026-01-05")
    assert len(before) == 3


def test_kpis_and_changes():
    df = small()
    now = metrics.filter_data(df, date(2026, 2, 1), date(2026, 2, 28))
    before = metrics.filter_data(df, date(2026, 1, 1), date(2026, 1, 31))
    result = {k.label: k for k in metrics.kpis(now, before)}
    assert result["Revenue"].value == 400 and result["Revenue"].previous == 350
    assert result["Orders"].value == 2  # order 1 has two lines but is one order
    assert result["Average order"].value == 200
    assert result["Customers"].value == 2
    assert result["Revenue"].change == pytest.approx(14.2857, rel=1e-3)


def test_no_change_without_earlier_data():
    kpi = metrics.kpis(small(), small().iloc[:0])[0]
    assert kpi.previous is None and kpi.change is None


def test_kpis_skip_customers_when_the_file_has_none():
    df = small().drop(columns="customer")
    assert [k.label for k in metrics.kpis(df, df.iloc[:0])] == ["Revenue", "Orders", "Average order"]


def test_revenue_over_time_fills_empty_periods():
    weekly = metrics.revenue_over_time(small(), "W-MON")
    assert 0 in weekly.values.tolist()  # the week of Jan 19 had no sales
    assert weekly.sum() == 750


def test_top_ranks_by_revenue_with_share():
    table = metrics.top(small(), "product")
    assert table.index.tolist() == ["A", "C", "B"]
    assert table.loc["A", "revenue"] == 400 and table.loc["A", "orders"] == 3
    assert table["share"].sum() == pytest.approx(100)


def test_weekday_is_an_average_not_a_sum(sales):
    days = metrics.by_weekday(sales)
    assert days.index.tolist() == metrics.WEEKDAYS
    daily = metrics.revenue_over_time(sales, "D")
    assert days.mean() == pytest.approx(daily.mean(), rel=0.01)


def test_new_vs_returning_uses_first_order_ever():
    df = small()
    feb = metrics.filter_data(df, date(2026, 2, 1), date(2026, 2, 28))
    table = metrics.new_vs_returning(feb, df)
    # In February ann is returning (first order in January) and cat is new.
    assert table.loc[pd.Timestamp("2026-02-01")].tolist() == [1, 1]


@pytest.mark.parametrize("value,text", [(950, "950"), (12_345, "12K"), (2_500_000, "2.5M")])
def test_money(value, text):
    assert metrics.money(value) == text


def test_insights_on_realistic_data(sales):
    found = metrics.insights(sales, sales)
    text = " ".join(found)
    assert "Best month: December" in text
    assert "on the same months a year earlier" in text
    assert "Tea is the top product" in text
    assert "top 20% of customers" in text


def test_insights_stay_quiet_on_tiny_data():
    assert metrics.insights(small().iloc[:1], small()) == []


def test_partial_last_month_is_not_called_best_or_worst(sales):
    # Cut the data mid-month: that half month must not count as a (bad) month.
    cut = sales[sales["date"] < "2026-06-15"]
    monthly = metrics._complete_months(metrics.revenue_over_time(cut), cut["date"].max())
    assert monthly.index[-1] == pd.Timestamp("2026-05-01")
