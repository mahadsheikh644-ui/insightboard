"""The page, run headless with Streamlit's test runner."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app" / "ui.py")


@pytest.fixture
def page():
    return AppTest.from_file(APP, default_timeout=120).run()


def test_start_page_asks_for_a_file(page):
    assert not page.exception
    assert "Upload your sales file" in page.info[0].value
    assert not page.metric


def test_sample_data_fills_the_dashboard(page):
    page.button(key="sample").click().run()
    assert not page.exception
    labels = [m.label for m in page.metric]
    assert labels == ["Revenue", "Orders", "Average order", "Customers"]
    assert all(m.delta for m in page.metric)  # last 12 months vs the 12 before
    assert any("Skipped 3" in c.value for c in page.caption)
    assert any("Forecast method: Trend and yearly seasonality" in c.value for c in page.caption)
    assert "What stands out" in page.markdown[-1].value or any("What stands out" in m.value for m in page.markdown)
    assert [s.value for s in page.subheader][:2] == ["Revenue over time", "Top products"]


def test_filters_change_the_numbers(page):
    page.button(key="sample").click().run()
    revenue = page.metric[0].value
    page.multiselect(key="cat-bazaar-gadgets-sales.csv").select("Audio").run()
    assert not page.exception
    assert page.metric[0].value != revenue


def test_forecast_hidden_when_range_ends_early(page):
    page.button(key="sample").click().run()
    page.date_input(key="dates-bazaar-gadgets-sales.csv").set_value((date(2025, 1, 1), date(2025, 6, 30))).run()
    assert not page.exception
    assert not any("Forecast method" in c.value for c in page.caption)
    assert not page.toggle
    assert page.metric[0].delta  # Jan-Jun 2025 still compares with the half year before
