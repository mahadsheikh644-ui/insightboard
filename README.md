# InsightBoard

**A sales dashboard from your own spreadsheet.** Upload the CSV or Excel export from your shop,
POS or accounting software, and you get revenue and order numbers compared with the previous
period, best sellers, best customers, cities, busy days, new vs returning customers, a 3-month
forecast and a short list of what stands out, written in plain words. No setup, no database, and
the file never leaves the server it runs on.

![Dashboard](docs/dashboard.jpg)

## What it does

- **Any sales export.** Columns are recognised by their names ("Order Date", "Invoice Date",
  "Qty", "Line Total", "Client", "Branch"...), and you can correct the guess. Amounts like
  `Rs 1,250` or `(300)` are cleaned; dates are read day-first or month-first (detected, or
  chosen). If there's no total column, revenue is quantity × unit price.
- **Honest about bad rows.** Blank lines, rows without a date or a readable amount are skipped and
  counted: "Using 22,616 of 22,619 rows. Skipped 3: ...".
- **Filters in one row**: date range, categories, cities. Every number and chart follows them.
- **Headline numbers** (revenue, orders, average order, customers) with the change against the same
  number of days just before.
- **"What stands out"**: best month, this quarter against the same months last year, top product,
  how much the top 20% of customers bring in, repeat customers, the busiest weekday and the
  fastest-growing category. Each one only appears when the data supports it.
- **Forecast** of the next 3 months, with a likely range and how wrong the method was when tested on
  the last 3 known months.
- **Every chart has its table** under it, and the **Excel report** has one sheet per table. The
  filtered rows can be downloaded as CSV.

![Forecast and best sellers](docs/forecast.jpg)

## How it works

| Part | Where |
|---|---|
| Reading CSV/Excel, finding columns, cleaning | `app/load.py` |
| Numbers, rankings, customers, insights | `app/metrics.py` |
| Forecast and backtest | `app/forecast.py` |
| Charts (Plotly) | `app/charts.py` |
| Excel report | `app/export.py` |
| The page (Streamlit) | `app/ui.py` |

**Design choices**

- **Half months don't count.** A month the data only partly covers is left out of monthly charts,
  insights and the forecast. Otherwise the last half month always looks like a crash.
- **Orders, not rows.** A two-item order is one order, so the average order value is right.
- **"New" means first order ever**, not first order inside the selected dates.
- **Forecast: Holt-Winters exponential smoothing** (statsmodels). With 2+ years of history it learns
  the yearly pattern (Eid, November sales, quiet summers); with 6-23 months it uses a damped trend;
  with less it says it can't forecast. It learns from all the history (with the category and city
  filters), and the range is at least as wide as the real error in the backtest, so it doesn't look
  surer than it is.
- **Charts that read clearly**: one axis per chart, one colour for revenue everywhere, a fixed
  colourblind-safe pair for new vs returning (checked with a palette validator), bars from zero,
  values on hover.

## Run it

```bash
pip install -r requirements.txt
streamlit run app/ui.py
```

**With Docker:**

```bash
docker compose up -d --build --wait
```

Open http://localhost:8504 and click **Use the sample shop's data**, or upload your own file
(up to 50 MB).

The sample, `samples/bazaar-gadgets-sales.csv`, is two years of orders (Dec 2024 - Nov 2026) for
a made-up electronics shop, made by `scripts/make_sample.py` with growth, seasons, busy weekends,
loyal customers and three broken rows on purpose.

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

48 tests cover reading CSV and Excel files, guessing columns, cleaning amounts and dates, skipped
rows, filters, the previous period, the headline numbers, rankings, new vs returning customers,
insights, partial months, the forecast (seasonal and trend-only, range, backtest), the charts, the
Excel report, and the page itself (Streamlit's test runner).

## Limits and next steps

- One file at a time, in memory; fine for hundreds of thousands of rows, not for many millions.
- Returns and refunds are counted only if they are negative amounts in the file.
- Possible additions: connect straight to Shopify, WooCommerce, Daraz or Google Sheets instead of
  uploading; profit with cost prices; a weekly email of the numbers; logins for a team.

## What I can build for you

**A business dashboard from your data.** Send me the spreadsheet or export you already have (sales,
stock, expenses, leads), and I'll turn it into a dashboard that answers your questions at a glance:
what's selling, who your best customers are, where money comes from, and what next month looks like.
It can read from your files, your shop or your database, and update itself.
