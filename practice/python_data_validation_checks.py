"""
Data validation / quality checks practice.

Why this matters in a pipeline:
  Bad rows should be caught *before* they land in a table other people
  report from. A small set of explicit checks (not-null, uniqueness,
  allowed values, numeric range, referential integrity) turns silent
  data corruption into a visible, countable failure you can quarantine
  or alert on -- instead of a wrong dashboard number found days later.

Design:
  - Each check is a small pure function returning a list of failures.
    A failure names the row index, the column, and what was wrong, so
    the bad rows can be logged / quarantined without re-running checks.
  - `validate_orders` composes the checks for one concrete table shape.
  - No external dependencies: rows are plain dicts, like records coming
    from a CSV reader or a REST API response.

Interview talking point:
  "I validate at ingestion: primary keys must be present and unique,
  amounts must be in range, statuses must be from a known set, and
  foreign keys must exist in the parent table. Failures are collected
  with reasons rather than raising on the first bad row, so one bad
  record does not block the rest of the batch."
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Failure:
    row_index: int
    column: str
    reason: str


def check_not_null(rows: list[dict], columns: list[str]) -> list[Failure]:
    """Required columns must be present and not None / empty string."""
    failures: list[Failure] = []
    for i, row in enumerate(rows):
        for col in columns:
            value = row.get(col)
            if value is None or (isinstance(value, str) and not value.strip()):
                failures.append(Failure(i, col, "missing required value"))
    return failures


def check_unique(rows: list[dict], column: str) -> list[Failure]:
    """A key column must not repeat (duplicates break upserts/joins)."""
    seen: dict = {}
    failures: list[Failure] = []
    for i, row in enumerate(rows):
        value = row.get(column)
        if value is None:
            continue  # not-null check reports this; avoid double noise
        if value in seen:
            failures.append(
                Failure(i, column, f"duplicate of row {seen[value]}: {value!r}")
            )
        else:
            seen[value] = i
    return failures


def check_allowed_values(
    rows: list[dict], column: str, allowed: set
) -> list[Failure]:
    """Categorical columns must use a known vocabulary (e.g. status)."""
    return [
        Failure(i, column, f"unexpected value {row.get(column)!r}")
        for i, row in enumerate(rows)
        if row.get(column) is not None and row.get(column) not in allowed
    ]


def check_numeric_range(
    rows: list[dict], column: str, minimum: float, maximum: float
) -> list[Failure]:
    """Numeric columns must be numbers inside a sane range."""
    failures: list[Failure] = []
    for i, row in enumerate(rows):
        value = row.get(column)
        if value is None:
            continue
        # bool is a subclass of int in Python -- reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            failures.append(Failure(i, column, f"not a number: {value!r}"))
        elif not (minimum <= value <= maximum):
            failures.append(
                Failure(i, column, f"{value} outside [{minimum}, {maximum}]")
            )
    return failures


def check_references(
    rows: list[dict], column: str, valid_keys: set
) -> list[Failure]:
    """Foreign keys must exist in the parent table (no orphan rows)."""
    return [
        Failure(i, column, f"no parent row for {row.get(column)!r}")
        for i, row in enumerate(rows)
        if row.get(column) is not None and row.get(column) not in valid_keys
    ]


ORDER_STATUSES = {"placed", "shipped", "delivered", "cancelled"}


def validate_orders(rows: list[dict], customer_ids: set) -> list[Failure]:
    """All quality checks for an `orders` batch, failures combined."""
    failures: list[Failure] = []
    failures += check_not_null(rows, ["order_id", "customer_id", "amount", "status"])
    failures += check_unique(rows, "order_id")
    failures += check_allowed_values(rows, "status", ORDER_STATUSES)
    failures += check_numeric_range(rows, "amount", minimum=0, maximum=1_000_000)
    failures += check_references(rows, "customer_id", customer_ids)
    return sorted(failures, key=lambda f: (f.row_index, f.column))


def split_valid_invalid(
    rows: list[dict], failures: list[Failure]
) -> tuple[list[dict], list[dict]]:
    """Partition rows so valid data loads and bad rows are quarantined."""
    bad = {f.row_index for f in failures}
    valid = [row for i, row in enumerate(rows) if i not in bad]
    invalid = [row for i, row in enumerate(rows) if i in bad]
    return valid, invalid


def _self_test() -> None:
    customers = {101, 102}
    rows = [
        {"order_id": 1, "customer_id": 101, "amount": 499.0, "status": "placed"},
        {"order_id": 2, "customer_id": 102, "amount": 0, "status": "delivered"},
        # duplicate order_id
        {"order_id": 2, "customer_id": 101, "amount": 10, "status": "placed"},
        # missing amount + unknown status
        {"order_id": 3, "customer_id": 101, "amount": None, "status": "lost"},
        # negative amount + orphan customer
        {"order_id": 4, "customer_id": 999, "amount": -5, "status": "shipped"},
        # amount sent as text by the source system
        {"order_id": 5, "customer_id": 102, "amount": "250", "status": "placed"},
    ]

    failures = validate_orders(rows, customers)
    by_row: dict[int, list[str]] = {}
    for f in failures:
        by_row.setdefault(f.row_index, []).append(f.column)

    assert 0 not in by_row and 1 not in by_row, by_row  # clean rows pass
    assert by_row[2] == ["order_id"], by_row
    assert sorted(by_row[3]) == ["amount", "status"], by_row
    assert sorted(by_row[4]) == ["amount", "customer_id"], by_row
    assert by_row[5] == ["amount"], by_row

    valid, invalid = split_valid_invalid(rows, failures)
    assert [r["order_id"] for r in valid] == [1, 2]
    assert len(invalid) == 4

    # Empty batch is valid -- it is a freshness/volume concern, not a
    # row-quality one, so it should not produce row failures.
    assert validate_orders([], customers) == []

    print(f"self-tests passed ({len(failures)} failures found in sample batch)")


if __name__ == "__main__":
    _self_test()
