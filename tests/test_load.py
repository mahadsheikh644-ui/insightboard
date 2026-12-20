import io

import pandas as pd
import pytest

from app.load import LoadError, guess_columns, guess_dayfirst, parse_amounts, prepare, read_table


def csv(text: str) -> pd.DataFrame:
    return read_table("sales.csv", text.strip().encode())


def test_reads_csv_with_semicolons_and_bom():
    frame = read_table("s.csv", "﻿Date;Amount\n01/02/2026;100\n".encode())
    assert list(frame.columns) == ["Date", "Amount"]


def test_reads_excel():
    out = io.BytesIO()
    pd.DataFrame({"Date": ["2026-01-05"], "Sales": [250]}).to_excel(out, index=False)
    frame = read_table("s.xlsx", out.getvalue())
    assert frame.iloc[0]["Sales"] == "250"


@pytest.mark.parametrize("name,data", [("s.pdf", b"x"), ("s.csv", b"only\n1\n"), ("s.xlsx", b"not excel")])
def test_rejects_bad_files(name, data):
    with pytest.raises(LoadError):
        read_table(name, data)


def test_guesses_columns_from_names():
    frame = csv("Invoice Date,Item,Qty,Rate,Line Total,Client,Branch\n01/01/2026,A,1,5,5,X,Y")
    mapping = guess_columns(frame)
    assert mapping["date"] == "Invoice Date"
    assert mapping["revenue"] == "Line Total"
    assert mapping["quantity"] == "Qty" and mapping["unit_price"] == "Rate"
    assert mapping["product"] == "Item" and mapping["customer"] == "Client" and mapping["region"] == "Branch"


def test_one_column_is_never_used_twice():
    mapping = guess_columns(csv("Order Date,Order Total\n01/01/2026,5"))
    assert mapping["date"] == "Order Date" and mapping["revenue"] == "Order Total"
    assert mapping["order_id"] is None


def test_parses_amounts_written_many_ways():
    values = parse_amounts(pd.Series(["Rs 1,250", "1,250.50", "(300)", "N/A", None, "-45"]))
    assert values.tolist()[:3] == [1250, 1250.5, -300]
    assert values.isna().tolist()[3:5] == [True, True]
    assert values.iloc[5] == -45


def test_detects_date_order():
    assert guess_dayfirst(pd.Series(["25/01/2026", "02/03/2026"])) is True
    assert guess_dayfirst(pd.Series(["01/25/2026", "03/02/2026"])) is False
    assert guess_dayfirst(pd.Series(["2026-01-25"])) is True  # ISO dates are unambiguous anyway


def test_prepare_cleans_and_reports_skipped_rows():
    frame = csv("""
Date,Order,Total,Product
31/01/2026,1,100,A
,2,50,B
01/02/2026,3,N/A,C
,,,
02/02/2026,4,"1,000",
""")
    clean, report = prepare(frame, guess_columns(frame))
    assert clean["revenue"].tolist() == [100, 1000]
    assert clean["date"].dt.strftime("%Y-%m-%d").tolist() == ["2026-01-31", "2026-02-02"]
    assert clean["product"].tolist() == ["A", "(none)"]
    assert report.rows_used == 2
    assert report.skipped == {"blank rows": 1, "without a valid date": 1, "without a valid amount": 1}
    assert "Skipped 3: 1 blank row" in report.summary()


def test_revenue_from_quantity_times_price():
    frame = csv("Date,Qty,Price\n2026-01-01,3,200\n2026-01-02,2,50")
    clean, _ = prepare(frame, guess_columns(frame))
    assert clean["revenue"].tolist() == [600, 100]


def test_month_first_dates_can_be_forced():
    frame = csv("Date,Total\n02/03/2026,1")
    clean, _ = prepare(frame, guess_columns(frame), dayfirst=False)
    assert clean["date"].iloc[0].month == 2


def test_rows_without_order_id_count_as_separate_orders():
    frame = csv("Date,Total\n2026-01-01,1\n2026-01-01,2")
    clean, _ = prepare(frame, guess_columns(frame))
    assert clean["order_id"].nunique() == 2


@pytest.mark.parametrize("mapping,message", [
    ({"date": None, "revenue": "Total"}, "date"),
    ({"date": "Date", "revenue": None, "quantity": "Total"}, "amount"),
])
def test_prepare_needs_date_and_amount(mapping, message):
    with pytest.raises(LoadError, match=message):
        prepare(csv("Date,Total\n2026-01-01,1"), mapping)


def test_prepare_fails_clearly_when_nothing_is_usable():
    frame = csv("Date,Total\nhello,world")
    with pytest.raises(LoadError, match="No rows"):
        prepare(frame, guess_columns(frame))
