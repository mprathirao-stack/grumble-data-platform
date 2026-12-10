"""The dlt API pull: paging, the lookback window, merging changed complaints, the status table."""

from datetime import UTC, datetime
from typing import Any

import duckdb
import httpx

from grumble.ingest import api


def hit(cid: int, received: str, response: str = "In progress") -> dict[str, Any]:
    return {
        "_source": {
            "complaint_id": str(cid),
            "date_received": f"{received}T10:00:00.000Z",
            "date_sent_to_company": f"{received}T10:05:00.000Z",
            "product": "Credit card",
            "sub_product": "General-purpose credit card or charge card",
            "issue": "Fees or interest",
            "sub_issue": None,
            "company": "SAMPLE CARD SERVICES LLC",
            "company_response": response,
            "company_public_response": None,
            "state": "IL",
            "zip_code": "606XX",
            "tags": None,
            "submitted_via": "Web",
            "timely": "Yes",
        },
        "sort": [int(datetime.fromisoformat(received).timestamp() * 1000), str(cid)],
    }


class FakeApi:
    """Serves `hits` the way the CFPB API does: filtered by date, newest first, paged by cursor."""

    def __init__(self, hits: list[dict[str, Any]], page_size: int):
        self.hits = hits
        self.page_size = page_size
        self.asked_from: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        received_from = params["date_received_min"]
        if "search_after" not in params:
            self.asked_from.append(received_from)
        rows = sorted(
            (h for h in self.hits if h["_source"]["date_received"][:10] >= received_from),
            key=lambda h: h["sort"],
            reverse=True,
        )
        if "search_after" in params:
            after = params["search_after"]
            keys = ["_".join(str(v) for v in h["sort"]) for h in rows]
            rows = rows[keys.index(after) + 1 :]
        page = rows[: self.page_size]
        meta = {
            "last_updated": "2026-12-09T12:00:00-05:00",
            "last_indexed": "2026-12-09T12:00:00-05:00",
            "total_record_count": 19739532,
            "is_data_stale": False,
            "has_data_issue": False,
            "license": "CC0",
            "break_points": {"2": [1, "x"]},
        }
        return httpx.Response(200, json={"hits": {"hits": page}, "_meta": meta})


def pull(tmp_path, fake: FakeApi, today: datetime, monkeypatch) -> None:
    monkeypatch.setattr(api, "PAGE_SIZE", fake.page_size)
    client = httpx.Client(base_url="https://api.test/", transport=httpx.MockTransport(fake))
    api.run(tmp_path / "wh.duckdb", tmp_path / "dlt", client=client, today=today, pause=0)


def rows(tmp_path, sql: str) -> list[tuple]:
    with duckdb.connect(str(tmp_path / "wh.duckdb"), read_only=True) as con:
        return con.sql(sql).fetchall()


def test_first_run_reads_the_last_30_days_across_pages(tmp_path, monkeypatch):
    fake = FakeApi(
        [hit(1, "2026-10-01"), hit(2, "2026-11-12"), hit(3, "2026-12-01"), hit(4, "2026-12-08")],
        page_size=2,
    )
    pull(tmp_path, fake, datetime(2026, 12, 9, 15, tzinfo=UTC), monkeypatch)

    assert fake.asked_from == ["2026-11-09"]  # 30 days before Dec 9: 1 is too old
    ids = rows(tmp_path, "select complaint_id from bronze_api.complaints order by 1")
    assert ids == [(2,), (3,), (4,)]  # two pages, chained by search_after


def test_a_later_run_looks_back_and_updates_changed_complaints(tmp_path, monkeypatch):
    first = FakeApi([hit(3, "2026-12-01"), hit(4, "2026-12-08")], page_size=10)
    pull(tmp_path, first, datetime(2026, 12, 9, tzinfo=UTC), monkeypatch)

    later = FakeApi(
        [
            hit(3, "2026-12-01", "Closed with explanation"),  # changed since the first run
            hit(4, "2026-12-08"),
            hit(5, "2026-12-14"),  # new
        ],
        page_size=10,
    )
    pull(tmp_path, later, datetime(2026, 12, 15, tzinfo=UTC), monkeypatch)

    # The high-water mark is Dec 8 (the newest complaint loaded); 30 days back from it is Nov 8.
    assert later.asked_from == ["2026-11-08"]
    assert rows(
        tmp_path, "select complaint_id, company_response from bronze_api.complaints order by 1"
    ) == [(3, "Closed with explanation"), (4, "In progress"), (5, "In progress")]


def test_every_run_records_the_apis_own_health_flags(tmp_path, monkeypatch):
    fake = FakeApi([hit(4, "2026-12-08")], page_size=10)
    pull(tmp_path, fake, datetime(2026, 12, 9, tzinfo=UTC), monkeypatch)
    pull(tmp_path, fake, datetime(2026, 12, 9, tzinfo=UTC), monkeypatch)
    assert rows(
        tmp_path,
        "select is_data_stale, has_data_issue, total_record_count, received_from"
        " from bronze_api.api_status",
    ) == [(False, False, 19739532, "2026-11-09"), (False, False, 19739532, "2026-11-08")]
