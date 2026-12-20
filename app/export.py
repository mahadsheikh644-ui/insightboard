"""The Excel report: one sheet per table on the dashboard, for the current filters."""

import io

import pandas as pd

from app import metrics
from app.forecast import Forecast


def report(df: pd.DataFrame, full: pd.DataFrame, kpis: list[metrics.Kpi], result: Forecast | None) -> bytes:
    sheets = {"Summary": pd.DataFrame(
        [{"Measure": k.label, "Value": round(k.value, 2),
          "Previous period": None if k.previous is None else round(k.previous, 2),
          "Change %": None if k.change is None else round(k.change, 1)} for k in kpis])}
    monthly = metrics.revenue_over_time(df, "MS").rename("Revenue").to_frame()
    monthly.index = monthly.index.strftime("%Y-%m")
    sheets["Revenue by month"] = monthly.reset_index(names="Month")
    if result is not None:
        sheets["Forecast"] = pd.DataFrame({
            "Month": result.expected.index.strftime("%Y-%m"), "Expected": result.expected.round(),
            "Low (80%)": result.low.round(), "High (80%)": result.high.round()})
    for column, title in (("product", "Products"), ("category", "Categories"),
                          ("customer", "Customers"), ("region", "Cities")):
        if column in df:
            table = metrics.top(df, column, n=10_000).round({"revenue": 2, "share": 2})
            sheets[title] = table.reset_index(names=title[:-1] if title != "Cities" else "City")
    sheets["Weekdays"] = metrics.by_weekday(df).round(2).rename("Average revenue").to_frame().reset_index(names="Day")
    if "customer" in df:
        table = metrics.new_vs_returning(df, full)
        table.index = table.index.strftime("%Y-%m")
        sheets["New vs returning"] = table.reset_index(names="Month")

    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            for column in sheet.columns:
                width = max(len(str(cell.value or "")) for cell in column)
                sheet.column_dimensions[column[0].column_letter].width = min(width + 2, 45)
            sheet.freeze_panes = "A2"
    return out.getvalue()
