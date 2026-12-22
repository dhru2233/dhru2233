"""
Idempotent ETL load practice — Day 4 (22 Dec 2026)

A tiny extract -> validate -> load pipeline into SQLite that is safe to
re-run, which is the first thing a real pipeline needs:

1. Extract: raw order rows, as they might arrive from a CSV/API.
2. Validate: bad rows (missing id, negative amount, unparseable date)
   are quarantined with a reason instead of crashing the whole load
   or silently entering the table.
3. Load: INSERT ... ON CONFLICT(order_id) DO UPDATE (an upsert), so
   running the same batch twice updates rows in place instead of
   duplicating them. This property is called idempotency: same input,
   same final state, however many times you run it.

Why it matters in interviews: pipelines fail halfway and get retried.
If a retry duplicates yesterday's orders, every total downstream is
wrong. An upsert on the natural key (order_id) makes retries safe.

Run:  python python_etl_idempotent_load.py
The script loads a sample batch twice and asserts the table is
identical after the second run, so it doubles as its own test.
Only the Python standard library is used (sqlite3, datetime).
"""

import sqlite3
from datetime import datetime

RAW_BATCH = [
    {"order_id": 101, "city": "Delhi", "amount": "1200.50", "order_date": "2026-12-20"},
    {"order_id": 102, "city": "Mumbai", "amount": "499", "order_date": "2026-12-20"},
    {"order_id": 103, "city": "Pune", "amount": "-50", "order_date": "2026-12-21"},   # bad: negative
    {"order_id": None, "city": "Jaipur", "amount": "300", "order_date": "2026-12-21"},  # bad: no id
    {"order_id": 104, "city": "Chennai", "amount": "abc", "order_date": "2026-12-21"},  # bad: not a number
    {"order_id": 105, "city": "Delhi", "amount": "750", "order_date": "21-13-2026"},    # bad: invalid date
]


def validate(rows):
    """Split raw rows into (clean, quarantined[(row, reason)])."""
    clean, quarantined = [], []
    for row in rows:
        if row["order_id"] is None:
            quarantined.append((row, "missing order_id"))
            continue
        try:
            amount = float(row["amount"])
        except (TypeError, ValueError):
            quarantined.append((row, "amount is not a number"))
            continue
        if amount < 0:
            quarantined.append((row, "negative amount"))
            continue
        try:
            datetime.strptime(row["order_date"], "%Y-%m-%d")
        except (TypeError, ValueError):
            quarantined.append((row, "invalid order_date"))
            continue
        clean.append(
            {
                "order_id": int(row["order_id"]),
                "city": row["city"].strip().title(),
                "amount": amount,
                "order_date": row["order_date"],
            }
        )
    return clean, quarantined


def load(conn, clean_rows):
    """Upsert clean rows; re-running the same batch changes nothing."""
    conn.executemany(
        """
        INSERT INTO orders (order_id, city, amount, order_date)
        VALUES (:order_id, :city, :amount, :order_date)
        ON CONFLICT(order_id) DO UPDATE SET
            city = excluded.city,
            amount = excluded.amount,
            order_date = excluded.order_date
        """,
        clean_rows,
    )
    conn.commit()


def snapshot(conn):
    return conn.execute(
        "SELECT order_id, city, amount, order_date FROM orders ORDER BY order_id"
    ).fetchall()


if __name__ == "__main__":
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE orders (
            order_id   INTEGER PRIMARY KEY,
            city       TEXT NOT NULL,
            amount     REAL NOT NULL CHECK (amount >= 0),
            order_date TEXT NOT NULL
        )
        """
    )

    clean, quarantined = validate(RAW_BATCH)
    print(f"clean rows: {len(clean)}, quarantined: {len(quarantined)}")
    for row, reason in quarantined:
        print(f"  quarantined {row} -> {reason}")
    assert len(clean) == 2 and len(quarantined) == 4

    # First load, then the exact same batch again (a pipeline retry).
    load(conn, clean)
    after_first = snapshot(conn)
    load(conn, clean)
    after_second = snapshot(conn)

    assert after_first == after_second, "re-run must not duplicate rows"
    assert len(after_second) == 2
    assert after_second[0] == (101, "Delhi", 1200.50, "2026-12-20")

    # A corrected amount for an existing order updates in place.
    load(conn, [{"order_id": 102, "city": "Mumbai", "amount": 549.0,
                 "order_date": "2026-12-20"}])
    rows = snapshot(conn)
    assert len(rows) == 2 and rows[1][2] == 549.0

    print("orders table:", rows)
    print("OK: idempotent load verified (retry-safe, bad rows quarantined)")
