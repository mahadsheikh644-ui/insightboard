"""Builds samples/bazaar-gadgets-sales.csv: two years of made-up orders for a made-up online shop.

The numbers follow patterns real shops have, so the dashboard has something to find:
growth, busy Ramadan/Eid weeks and November sales, quieter summers, busier weekends, some
customers who come back often, and a few broken rows that the app should skip and report.
Run: python scripts/make_sample.py
"""

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "samples" / "bazaar-gadgets-sales.csv"
START, END = date(2024, 12, 1), date(2026, 11, 30)

# category -> [(product, price in rupees, how popular)]
CATALOG = {
    "Phone accessories": [("Fast charger 25W", 2499, 9), ("USB-C cable 2m", 899, 10),
                          ("Phone case (silicone)", 1299, 8), ("Power bank 20000mAh", 5499, 6)],
    "Audio": [("Wireless earbuds", 8999, 7), ("Bluetooth speaker", 6499, 4),
              ("Over-ear headphones", 14999, 2)],
    "Wearables": [("Smart watch S2", 14500, 4), ("Fitness band", 5999, 5)],
    "Computer": [("Wireless mouse", 2199, 6), ("Mechanical keyboard", 11999, 2),
                 ("Laptop stand", 3999, 3), ("1TB external SSD", 21999, 1)],
    "Home": [("Smart bulb", 1899, 5), ("Wi-Fi camera", 9499, 3), ("Smart plug", 2299, 4)],
}
CITIES = {"Karachi": 0.32, "Lahore": 0.30, "Islamabad": 0.16, "Rawalpindi": 0.08,
          "Faisalabad": 0.07, "Multan": 0.07}
FIRST = ["Ali", "Ahmed", "Ayesha", "Fatima", "Hassan", "Hira", "Usman", "Zainab", "Bilal", "Sana",
         "Omar", "Maryam", "Hamza", "Iqra", "Saad", "Noor", "Fahad", "Amna", "Talha", "Mahnoor"]
LAST = ["Khan", "Ahmed", "Malik", "Hussain", "Qureshi", "Sheikh", "Butt", "Chaudhry", "Raza", "Iqbal"]
# Eid ul-Fitr dates; the two weeks before are the busiest of the year.
EIDS = [date(2025, 3, 31), date(2026, 3, 20)]


def day_factor(day: date) -> float:
    months = (day.year - START.year) * 12 + day.month - 1
    factor = 1.0 + 0.025 * months                                    # steady growth
    factor *= {6: 0.85, 7: 0.8, 8: 0.85, 11: 1.35, 12: 1.15}.get(day.month, 1.0)
    if day.month == 11 and day.day in (11, 28, 29):                 # 11.11 and Black Friday
        factor *= 2.5
    if any(timedelta(0) <= eid - day <= timedelta(14) for eid in EIDS):
        factor *= 1.8
    if day.weekday() in (5, 6):
        factor *= 1.25
    return factor


def main():
    rng = np.random.default_rng(42)
    products = [(cat, name, price, weight) for cat, items in CATALOG.items() for name, price, weight in items]
    weights = np.array([p[3] for p in products], dtype=float)
    weights /= weights.sum()
    # 9,000 customers; a few buy far more often than the rest (as in most shops).
    customers = [f"{rng.choice(FIRST)} {rng.choice(LAST)} #{i:04d}" for i in range(1, 9001)]
    loyalty = rng.pareto(1.6, len(customers)) + 1
    loyalty /= loyalty.sum()
    home_city = rng.choice(list(CITIES), size=len(customers), p=list(CITIES.values()))

    rows, order_no, day = [], 10000, START
    while day <= END:
        for _ in range(rng.poisson(14 * day_factor(day))):
            order_no += 1
            who = rng.choice(len(customers), p=loyalty)
            for line in range(1 + (rng.random() < 0.25)):  # a quarter of orders have two items
                cat, name, price, _ = products[rng.choice(len(products), p=weights)]
                qty = 1 + (rng.random() < 0.15) + (rng.random() < 0.05)
                discount = 0.1 if day.month == 11 and rng.random() < 0.5 else 0.0
                rows.append({
                    "Order ID": f"BG-{order_no}", "Order Date": day.strftime("%d/%m/%Y"),
                    "Customer": customers[who], "City": home_city[who], "Category": cat,
                    "Product": name, "Quantity": qty, "Unit Price": price,
                    "Total": round(qty * price * (1 - discount)),
                })
        day += timedelta(days=1)

    frame = pd.DataFrame(rows)
    # A few broken rows, like any real export has: no date, a text price, a blank line.
    broken = [frame.iloc[5].copy(), frame.iloc[50].copy(), frame.iloc[500].copy()]
    broken[0]["Order Date"] = ""
    broken[1]["Total"] = "N/A"
    broken[2][:] = ""
    frame = pd.concat([frame, pd.DataFrame(broken)], ignore_index=True)
    OUT.parent.mkdir(exist_ok=True)
    frame.to_csv(OUT, index=False)
    print(f"Wrote {len(frame):,} rows ({frame['Order ID'].nunique():,} orders) to {OUT}")


if __name__ == "__main__":
    main()
