import numpy as np
import pandas as pd
import pytest


def make_sales(months: int = 30, seed: int = 1, start: str = "2024-01-01") -> pd.DataFrame:
    """Daily orders with growth and a yearly pattern (December busy), in cleaned form."""
    rng = np.random.default_rng(seed)
    days = pd.date_range(start, periods=1, freq="D").append(
        pd.date_range(start, pd.Timestamp(start) + pd.DateOffset(months=months) - pd.Timedelta(days=1))[1:])
    rows, order = [], 0
    for day in days:
        level = (1 + 0.02 * ((day.year - days[0].year) * 12 + day.month)) * (1.6 if day.month == 12 else 1)
        for _ in range(rng.poisson(5 * level)):
            order += 1
            rows.append({"date": day, "order_id": str(order), "revenue": float(rng.integers(500, 1500)),
                         "quantity": 1.0, "product": rng.choice(["Tea", "Coffee", "Cake"], p=[0.5, 0.3, 0.2]),
                         "category": rng.choice(["Drinks", "Food"]), "customer": f"C{rng.integers(1, 200)}",
                         "region": rng.choice(["North", "South"])})
    return pd.DataFrame(rows)


@pytest.fixture(scope="session")
def sales():
    return make_sales()
