import io

import openpyxl

from app import charts, metrics
from app.export import report
from app.forecast import complete_months, forecast


def test_trend_chart_with_forecast(sales):
    monthly = complete_months(metrics.revenue_over_time(sales, "D"))
    fig = charts.revenue_trend(monthly, forecast(monthly))
    names = [trace.name for trace in fig.data]
    assert names[:3] == ["Revenue", "Likely range (80%)", "Forecast"]
    assert fig.layout.showlegend is True
    # One y-axis only, and every line is 2px.
    assert "yaxis2" not in fig.to_plotly_json()["layout"]
    assert all(trace.line.width == 2 for trace in fig.data if trace.mode and "lines" in trace.mode
               and trace.name != "Likely range (80%)")


def test_single_series_charts_have_no_legend(sales):
    assert charts.revenue_trend(metrics.revenue_over_time(sales)).layout.showlegend is False
    assert charts.ranking(metrics.top(sales, "product"), "Product").layout.showlegend is False


def test_ranking_puts_biggest_on_top(sales):
    table = metrics.top(sales, "product")
    fig = charts.ranking(table, "Product")
    assert list(fig.data[0].y)[-1] == table.index[0]


def test_customer_chart_colors_follow_the_kind(sales):
    fig = charts.customers(metrics.new_vs_returning(sales, sales))
    colors = {trace.name: trace.marker.color for trace in fig.data}
    assert colors == {"Returning customers": charts.BLUE, "New customers": charts.ORANGE}


def test_excel_report_has_a_sheet_per_table(sales):
    monthly = complete_months(metrics.revenue_over_time(sales, "D"))
    kpis = metrics.kpis(sales, sales.iloc[:0])
    book = openpyxl.load_workbook(io.BytesIO(report(sales, sales, kpis, forecast(monthly))))
    assert book.sheetnames == ["Summary", "Revenue by month", "Forecast", "Products", "Categories",
                               "Customers", "Cities", "Weekdays", "New vs returning"]
    summary = book["Summary"]
    assert summary["A2"].value == "Revenue" and summary["B2"].value == round(sales["revenue"].sum(), 2)
    assert book["Products"]["A1"].value == "Product"


def test_excel_report_without_optional_columns(sales):
    df = sales[["date", "order_id", "revenue", "quantity"]]
    book = openpyxl.load_workbook(io.BytesIO(report(df, df, metrics.kpis(df, df.iloc[:0]), None)))
    assert book.sheetnames == ["Summary", "Revenue by month", "Weekdays"]
