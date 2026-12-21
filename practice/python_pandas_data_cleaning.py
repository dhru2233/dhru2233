"""
Pandas data-cleaning practice — Day 3 (21 Dec 2026)

A small, realistic cleaning pipeline for messy sales CSV data:
1. Standardise column names (strip, lower-case, spaces -> underscores)
2. Trim whitespace in text columns and normalise city casing
3. Parse dates safely (bad dates become NaT, then are reported)
4. Coerce numeric columns, drop exact duplicate rows
5. Fill missing quantity with 0 only where it is safe, flag missing price
6. Validate: no negative amounts, order_id is unique after de-duplication

Run:  python python_pandas_data_cleaning.py
The script builds a tiny in-memory sample, cleans it, and asserts the
expected result, so it doubles as its own test.
"""

import pandas as pd


def clean_sales(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # 1. Column names: " Order ID " -> "order_id"
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # 2. Text columns: trim spaces; title-case city so "delhi"/"DELHI" match
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].astype("string").str.strip()
    if "city" in df.columns:
        df["city"] = df["city"].str.title()

    # 3. Dates: mixed formats ("2026-12-01", "02/12/2026") parsed with
    #    format="mixed"; invalid values -> NaT instead of crashing
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce", format="mixed", dayfirst=True)

    # 4. Numbers stored as text ("1,200", " 3 ") -> real numbers
    df["quantity"] = pd.to_numeric(
        df["quantity"].astype("string").str.replace(",", "", regex=False),
        errors="coerce",
    )
    df["price"] = pd.to_numeric(
        df["price"].astype("string").str.replace(",", "", regex=False),
        errors="coerce",
    )

    # 5. Exact duplicates out; missing quantity -> 0, missing price stays
    #    NaN and is flagged, because inventing a price would corrupt totals.
    df = df.drop_duplicates()
    df["quantity"] = df["quantity"].fillna(0).astype(int)
    df["price_missing"] = df["price"].isna()

    # 6. Derived amount only where price is known
    df["amount"] = df["quantity"] * df["price"]

    return df.reset_index(drop=True)


def validate(df: pd.DataFrame) -> None:
    assert df["order_id"].is_unique, "order_id must be unique after cleaning"
    assert (df["quantity"] >= 0).all(), "quantity cannot be negative"
    known = df.loc[~df["price_missing"], "amount"]
    assert (known >= 0).all(), "amount cannot be negative"
    assert df["order_date"].notna().all(), "unparseable dates need review"


if __name__ == "__main__":
    raw = pd.DataFrame(
        {
            " Order ID ": ["A1", "A2", "A2", "A3", "A4"],
            "City": [" delhi ", "MUMBAI", "MUMBAI", "Pune", "delhi"],
            "Order Date": ["2026-12-01", "02/12/2026", "02/12/2026",
                           "2026-12-03", "2026-12-04"],
            "Quantity": ["2", " 3 ", " 3 ", None, "1"],
            "Price": ["1,200", "500", "500", "750", None],
        }
    )

    cleaned = clean_sales(raw)
    validate(cleaned)

    # Duplicate A2 row removed; A3 quantity filled with 0;
    # A4 price missing -> flagged, amount is NaN (not silently 0).
    assert len(cleaned) == 4
    assert cleaned.loc[cleaned["order_id"] == "A1", "amount"].iloc[0] == 2400
    assert cleaned.loc[cleaned["order_id"] == "A3", "quantity"].iloc[0] == 0
    assert bool(cleaned.loc[cleaned["order_id"] == "A4", "price_missing"].iloc[0])
    assert cleaned["city"].tolist() == ["Delhi", "Mumbai", "Pune", "Delhi"]

    print(cleaned.to_string(index=False))
    print("\nAll checks passed.")
