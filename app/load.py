"""Reading a sales export (CSV or Excel), finding its columns, and cleaning it.

Every shop's export looks different, so nothing assumes fixed column names: columns are
guessed from their names, and the page lets you correct the guess. After cleaning, the data
always has the same standard columns, whatever the file looked like.
"""

import io
import re
from dataclasses import dataclass, field

import pandas as pd

# Standard columns after cleaning. Only date and revenue are required.
FIELDS = {
    "date": "Date", "revenue": "Revenue (line total)", "quantity": "Quantity",
    "unit_price": "Unit price", "order_id": "Order ID", "product": "Product",
    "category": "Category", "customer": "Customer", "region": "City / region",
}
# Words that usually appear in each column's name, most specific first.
HINTS = {
    "date": ["order date", "invoice date", "sale date", "date", "day", "created"],
    "revenue": ["total", "revenue", "sales", "amount", "line total", "net", "value"],
    "quantity": ["quantity", "qty", "units", "pcs"],
    "unit_price": ["unit price", "price", "rate"],
    "order_id": ["order id", "order no", "order number", "invoice", "receipt", "order", "bill"],
    "product": ["product", "item", "sku", "description"],
    "category": ["category", "department", "group", "type"],
    "customer": ["customer", "client", "buyer", "name"],
    "region": ["city", "region", "branch", "store", "location", "area", "country"],
}


class LoadError(Exception):
    pass


@dataclass
class Report:
    rows_in: int
    rows_used: int = 0
    skipped: dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        text = f"Using {self.rows_used:,} of {self.rows_in:,} rows."
        if self.skipped:
            reasons = ", ".join(f"{n:,} {why.replace('rows', 'row') if n == 1 else why}"
                                for why, n in self.skipped.items())
            text += f" Skipped {sum(self.skipped.values()):,}: {reasons}."
        return text


def read_table(filename: str, data: bytes) -> pd.DataFrame:
    name = filename.lower()
    try:
        if name.endswith((".xlsx", ".xlsm")):
            frame = pd.read_excel(io.BytesIO(data), dtype=str)
        elif name.endswith((".csv", ".txt")):
            text = _decode(data)
            frame = pd.read_csv(io.StringIO(text), dtype=str, sep=_separator(text), skip_blank_lines=False)
        else:
            raise LoadError("Upload a CSV or Excel (.xlsx) file")
    except LoadError:
        raise
    except Exception as exc:
        raise LoadError(f"Could not read the file: {exc}") from None
    frame.columns = [str(c).strip() for c in frame.columns]
    if frame.empty or len(frame.columns) < 2:
        raise LoadError("The file has no data, or only one column")
    return frame


def _separator(text: str) -> str:
    """Comma, semicolon (European Excel), tab or pipe: whichever the header line uses most."""
    header = next((line for line in text.splitlines() if line.strip()), "")
    return max([",", ";", "\t", "|"], key=header.count)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def guess_columns(frame: pd.DataFrame) -> dict[str, str | None]:
    """Standard field -> column name in the file (None when there's no likely match)."""
    lowered = {c: re.sub(r"[_\-]+", " ", c.lower()) for c in frame.columns}
    taken, mapping = set(), {}
    for fld, hints in HINTS.items():
        mapping[fld] = None
        for hint in hints:
            match = next((c for c, low in lowered.items() if c not in taken and low == hint), None) or \
                    next((c for c, low in lowered.items() if c not in taken and hint in low), None)
            if match:
                mapping[fld] = match
                taken.add(match)
                break
    return mapping


def parse_amounts(values: pd.Series) -> pd.Series:
    """'Rs 1,250', '1,250.50', '(300)', '-' -> numbers; anything else -> NaN."""
    text = values.astype("string").str.strip()
    negative = text.str.startswith("(") & text.str.endswith(")")
    text = text.str.replace(r"[^\d.\-]", "", regex=True)
    numbers = pd.to_numeric(text, errors="coerce").astype("float64")
    return numbers.where(~negative.fillna(False).to_numpy(), -numbers)


def guess_dayfirst(values: pd.Series) -> bool:
    """True for 31/12/2026 style dates. Decided by a part that can only be a day (13-31)."""
    parts = values.dropna().astype(str).str.extract(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}")
    if parts.dropna().empty:
        return True
    first, second = pd.to_numeric(parts[0]), pd.to_numeric(parts[1])
    if (second > 12).any() and not (first > 12).any():
        return False
    return True


def prepare(frame: pd.DataFrame, mapping: dict[str, str | None],
            dayfirst: bool | None = None) -> tuple[pd.DataFrame, Report]:
    """The cleaned data with standard columns, and a report of what was skipped."""
    if not mapping.get("date"):
        raise LoadError("Choose the column that holds the sale date")
    can_compute = mapping.get("quantity") and mapping.get("unit_price")
    if not mapping.get("revenue") and not can_compute:
        raise LoadError("Choose the column with the sale amount (or both quantity and unit price)")

    report = Report(rows_in=len(frame))
    blank = frame.isna().all(axis=1) | frame.astype("string").apply(lambda c: c.str.strip() == "").all(axis=1)
    frame = frame[~blank.fillna(False)]
    if blank.sum():
        report.skipped["blank rows"] = int(blank.sum())

    raw_dates = frame[mapping["date"]]
    if dayfirst is None:
        dayfirst = guess_dayfirst(raw_dates)
    out = pd.DataFrame(index=frame.index)
    out["date"] = pd.to_datetime(raw_dates, errors="coerce", dayfirst=dayfirst, format="mixed")
    if mapping.get("quantity"):
        out["quantity"] = parse_amounts(frame[mapping["quantity"]])
    if mapping.get("revenue"):
        out["revenue"] = parse_amounts(frame[mapping["revenue"]])
    else:
        out["revenue"] = out["quantity"] * parse_amounts(frame[mapping["unit_price"]])
    for fld in ("order_id", "product", "category", "customer", "region"):
        if mapping.get(fld):
            out[fld] = frame[mapping[fld]].astype("string").str.strip().replace("", pd.NA)

    no_date, no_amount = out["date"].isna(), out["revenue"].isna()
    if no_date.sum():
        report.skipped["without a valid date"] = int(no_date.sum())
    if (no_amount & ~no_date).sum():
        report.skipped["without a valid amount"] = int((no_amount & ~no_date).sum())
    out = out[~no_date & ~no_amount].copy()
    if out.empty:
        raise LoadError("No rows have both a valid date and an amount. Check the chosen columns.")

    if "order_id" not in out:
        out["order_id"] = out.index.astype(str)  # every row is its own order
    for fld in ("product", "category", "customer", "region"):
        if fld in out:
            out[fld] = out[fld].fillna("(none)")
    if "quantity" not in out:
        out["quantity"] = 1.0
    out["quantity"] = out["quantity"].fillna(1)
    report.rows_used = len(out)
    return out.sort_values("date").reset_index(drop=True), report
