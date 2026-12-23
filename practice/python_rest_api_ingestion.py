"""
REST API ingestion practice — Day 5 (23 Dec 2026)

Pulling data from a REST API looks like one GET request, but a real
ingestion job has to handle three things that break naive scripts:

1. Pagination: APIs return one page at a time. Keep requesting the
   next page until the API says there is no more data (here: a
   `next_page` field that becomes None). Stopping after page 1
   silently loses most of the data.
2. Transient failures: a 429 (rate limited) or 503 (temporarily
   unavailable) is not a reason to crash the pipeline. Retry with
   exponential backoff — wait 1s, then 2s, then 4s — and give up
   only after a few attempts. A 4xx like 404 will never succeed on
   retry, so fail fast instead of wasting time.
3. Duplicates across pages: if new rows are inserted while you are
   paging, the same record can appear on two pages. Deduplicate by
   the natural key (id) so downstream tables do not double-count.

The HTTP call is injected as a `fetch_page` function so the logic
can be tested without a network: the demo below uses a fake API
that paginates, fails once with 503, and repeats a record.

Run:  python python_rest_api_ingestion.py
Only the Python standard library is used.
"""

import time

RETRYABLE = {429, 500, 502, 503, 504}


class ApiError(Exception):
    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


def fetch_with_retry(fetch_page, page, max_attempts=4, sleep=time.sleep):
    """Fetch one page, retrying transient errors with backoff."""
    delay = 1
    for attempt in range(1, max_attempts + 1):
        try:
            return fetch_page(page)
        except ApiError as err:
            if err.status not in RETRYABLE or attempt == max_attempts:
                raise
            sleep(delay)
            delay *= 2


def ingest(fetch_page, sleep=time.sleep):
    """Page through the whole API, returning deduplicated records."""
    records_by_id = {}
    duplicates = 0
    page = 1
    while page is not None:
        payload = fetch_with_retry(fetch_page, page, sleep=sleep)
        for record in payload["results"]:
            if record["id"] in records_by_id:
                duplicates += 1
            records_by_id[record["id"]] = record
        page = payload.get("next_page")
    return list(records_by_id.values()), duplicates


def make_fake_api():
    """A fake paginated API: page 2 fails once, id 3 repeats."""
    pages = {
        1: {"results": [{"id": 1, "city": "Delhi"}, {"id": 2, "city": "Pune"}],
            "next_page": 2},
        2: {"results": [{"id": 3, "city": "Mumbai"}, {"id": 3, "city": "Mumbai"}],
            "next_page": 3},
        3: {"results": [{"id": 4, "city": "Jaipur"}], "next_page": None},
    }
    state = {"page2_failed": False}

    def fetch_page(page):
        if page == 2 and not state["page2_failed"]:
            state["page2_failed"] = True
            raise ApiError(503, "temporarily unavailable")
        if page not in pages:
            raise ApiError(404, "no such page")
        return pages[page]

    return fetch_page


if __name__ == "__main__":
    waits = []
    records, duplicates = ingest(make_fake_api(), sleep=waits.append)
    print(f"records: {records}")
    print(f"duplicates skipped: {duplicates}, backoff waits: {waits}")
    assert [r["id"] for r in records] == [1, 2, 3, 4]
    assert duplicates == 1
    assert waits == [1]  # one 503 -> one 1s backoff, then success

    # A 404 must fail fast, with no retries.
    def always_404(page):
        raise ApiError(404, "not found")

    try:
        fetch_with_retry(always_404, 1, sleep=waits.append)
        raise AssertionError("expected ApiError")
    except ApiError as err:
        assert err.status == 404
    assert waits == [1]  # no extra waits for the 404

    print("All checks passed.")
