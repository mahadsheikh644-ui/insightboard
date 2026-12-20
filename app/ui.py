"""InsightBoard page. Run: streamlit run app/ui.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # `streamlit run` adds only app/

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app import charts, metrics  # noqa: E402
from app.export import report  # noqa: E402
from app.forecast import MIN_MONTHS, complete_months, forecast  # noqa: E402
from app.load import FIELDS, LoadError, guess_columns, prepare, read_table  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "bazaar-gadgets-sales.csv"
NONE = "(not in my file)"

st.set_page_config(page_title="InsightBoard", page_icon="📊", layout="wide")
state = st.session_state


@st.cache_data(show_spinner=False)
def load(name: str, data: bytes) -> pd.DataFrame:
    return read_table(name, data)


@st.cache_data(show_spinner="Working out the forecast...")
def cached_forecast(monthly: pd.Series):
    return forecast(monthly)


def show_table(frame: pd.DataFrame, label: str = "Table"):
    with st.expander(label):
        st.dataframe(frame, width="stretch")


st.title("InsightBoard")
st.write("A sales dashboard from your own spreadsheet. Upload a CSV or Excel export from your "
         "shop, POS or accounting software: no setup, and your data stays on this server.")

upload_col, sample_col = st.columns([3, 1], vertical_alignment="bottom")
upload = upload_col.file_uploader("Sales file (CSV or Excel)", type=["csv", "txt", "xlsx", "xlsm"])
if sample_col.button("Use the sample shop's data", key="sample", width="stretch"):
    state.source = "sample"
if upload is not None:
    state.source = "upload"

if state.get("source") == "upload" and upload is not None:
    name, data = upload.name, upload.getvalue()
elif state.get("source") == "sample":
    name, data = SAMPLE.name, SAMPLE.read_bytes()
else:
    st.info("Upload your sales file, or try the sample: two years of orders from a made-up "
            "electronics shop, **Bazaar Gadgets**.")
    st.stop()

try:
    raw = load(name, data)
except LoadError as exc:
    st.error(str(exc))
    st.stop()

# ---------- which column is which ----------
guess = guess_columns(raw)
with st.expander(f"Columns in **{name}** (check these if the numbers look wrong)",
                 expanded=not (guess["date"] and (guess["revenue"] or guess["unit_price"]))):
    options = [NONE] + list(raw.columns)
    cols = st.columns(5)
    mapping = {}
    for i, (fld, label) in enumerate(FIELDS.items()):
        chosen = cols[i % 5].selectbox(label, options, index=options.index(guess[fld]) if guess[fld] else 0,
                                       key=f"map-{fld}-{name}")
        mapping[fld] = None if chosen == NONE else chosen
    order = cols[0].radio("Dates are written", ["Detect", "Day first (31/12)", "Month first (12/31)"],
                          key=f"dayfirst-{name}", horizontal=False)
    dayfirst = {"Detect": None, "Day first (31/12)": True, "Month first (12/31)": False}[order]
    st.caption("Revenue is taken from the revenue column, or quantity × unit price when there is none.")

try:
    full, quality = prepare(raw, mapping, dayfirst)
except LoadError as exc:
    st.error(str(exc))
    st.stop()
st.caption(quality.summary())

# ---------- filters, in one row ----------
first_day, last_day = full["date"].min().date(), full["date"].max().date()
f1, f2, f3 = st.columns([2, 2, 2])
# Open on the last 12 months when there is more, so the numbers compare with the year before.
default_start = max(first_day, last_day - pd.Timedelta(days=364).to_pytimedelta())
picked = f1.date_input("Dates", (default_start, last_day), min_value=first_day, max_value=last_day,
                       key=f"dates-{name}")
start, end = (picked if isinstance(picked, tuple) and len(picked) == 2 else (first_day, last_day))
filters = {}
if "category" in full:
    filters["categories"] = f2.multiselect("Categories", sorted(full["category"].unique()),
                                           placeholder="All categories", key=f"cat-{name}")
if "region" in full:
    filters["regions"] = f3.multiselect("Cities / regions", sorted(full["region"].unique()),
                                        placeholder="All", key=f"reg-{name}")
df = metrics.filter_data(full, start, end, **filters)
if df.empty:
    st.warning("No sales match these filters.")
    st.stop()
before = metrics.previous_period(full, start, end, **filters)

# ---------- headline numbers ----------
kpis = metrics.kpis(df, before)
days = (end - start).days + 1
for column, kpi in zip(st.columns(len(kpis)), kpis):
    value = metrics.money(kpi.value) if kpi.label in ("Revenue", "Average order") else f"{kpi.value:,.0f}"
    delta = None if kpi.change is None else f"{kpi.change:+.1f}%"
    column.metric(kpi.label, value, delta, border=True)
if before.empty:
    st.caption("No earlier data to compare with.")
else:
    st.caption(f"Changes compare with the {days} days before {start:%d %b %Y}.")

found = metrics.insights(df, full)
if found:
    with st.container(border=True):
        st.markdown("**What stands out**\n\n" + "\n".join(f"- {line}" for line in found))

# ---------- revenue over time and forecast ----------
st.subheader("Revenue over time")
monthly = complete_months(metrics.revenue_over_time(df, "D"))
# The forecast learns from all history (with the category and city filters), not only the
# dates shown, and is offered when the range reaches the latest data.
history = complete_months(metrics.revenue_over_time(
    metrics.filter_data(full, first_day, last_day, **filters), "D"))
can_forecast = end == last_day and len(history) and len(monthly) and history.index[-1] == monthly.index[-1]
result = cached_forecast(history) if can_forecast else None
if len(monthly) >= 3:
    show_forecast = can_forecast and st.toggle("Show the next 3 months' forecast", value=True, key="forecast")
    if not show_forecast:
        result = None
    st.plotly_chart(charts.revenue_trend(monthly, result), width="stretch", config={"displayModeBar": False})
    if show_forecast and result is None:
        st.caption(f"A forecast needs at least {MIN_MONTHS} full months of sales.")
    elif result is not None:
        accuracy = (f" Tested on the last 3 known months, it was off by {result.backtest_error:.0f}% on average."
                    if result.backtest_error is not None else "")
        st.caption(f"Forecast method: {result.method}. The shaded band is where the result should "
                   f"land about 8 times out of 10.{accuracy} Only full months are shown.")
    table = monthly.rename("Revenue").to_frame()
    if result is not None:
        table = pd.concat([table, pd.DataFrame({"Forecast": result.expected, "Low (80%)": result.low,
                                                "High (80%)": result.high})])
    table.index = table.index.strftime("%b %Y")
    show_table(table.round(0))
else:
    weekly = metrics.revenue_over_time(df, "W-MON")
    st.plotly_chart(charts.revenue_trend(weekly), width="stretch", config={"displayModeBar": False})
    st.caption("Weekly revenue (pick at least 3 full months to see months and a forecast).")
    show_table(weekly.rename("Revenue").to_frame())

# ---------- what sells ----------
left, right = st.columns(2)
if "product" in df:
    with left:
        st.subheader("Top products")
        products = metrics.top(df, "product")
        st.plotly_chart(charts.ranking(products, "Product"), width="stretch", config={"displayModeBar": False})
        show_table(products.round({"revenue": 0, "share": 1}))
if "category" in df:
    with right:
        st.subheader("Categories")
        categories = metrics.top(df, "category", 20)
        st.plotly_chart(charts.ranking(categories, "Category"), width="stretch", config={"displayModeBar": False})
        show_table(categories.round({"revenue": 0, "share": 1}))

# ---------- customers ----------
if "customer" in df:
    left, right = st.columns(2)
    with left:
        st.subheader("New and returning customers")
        table = metrics.new_vs_returning(df, full)
        st.plotly_chart(charts.customers(table), width="stretch", config={"displayModeBar": False})
        shown = table.copy()
        shown.index = shown.index.strftime("%b %Y")
        show_table(shown)
    with right:
        st.subheader("Top customers")
        best = metrics.top(df, "customer")
        st.plotly_chart(charts.ranking(best, "Customer"), width="stretch", config={"displayModeBar": False})
        show_table(best.round({"revenue": 0, "share": 1}))

left, right = st.columns(2)
if "region" in df:
    with left:
        st.subheader("Cities / regions")
        regions = metrics.top(df, "region", 15)
        st.plotly_chart(charts.ranking(regions, "City"), width="stretch", config={"displayModeBar": False})
        show_table(regions.round({"revenue": 0, "share": 1}))
with right:
    st.subheader("By day of the week")
    days_table = metrics.by_weekday(df)
    st.plotly_chart(charts.weekday(days_table), width="stretch", config={"displayModeBar": False})
    st.caption("Average revenue on each day of the week.")
    show_table(days_table.round(0).rename("Average revenue").to_frame())

# ---------- downloads ----------
st.divider()
d1, d2, _ = st.columns([1, 1, 3])
d1.download_button("Download Excel report", report(df, full, kpis, result), "sales-report.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="xlsx")
d2.download_button("Download the filtered data (CSV)", df.to_csv(index=False).encode("utf-8-sig"),
                   "sales-filtered.csv", mime="text/csv", key="csv")
