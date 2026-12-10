"""Daily pull of recent complaints from the CFPB's search API, with dlt.

Why an API pull when the bulk file has everything: the API has each complaint's time of day, and
pulling only recent complaints is small and fast. Complaints keep changing for weeks after they are
published (most start "In progress"), so every run re-reads a lookback window and merges on
complaint_id: a complaint seen before is updated in place, a new one is added.

dlt keeps the high-water mark (the newest date_received loaded) in its state. Each run asks the API
for everything received since that mark minus the lookback window (dlt's `lag`).

Two tables land in the warehouse's `bronze_api` schema:
- complaints: one row per complaint, merged on complaint_id.
- api_status: one row per run with the CFPB's own health flags (last updated, stale, data issue).
"""

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import dlt
import httpx
from dlt.common.pipeline import LoadInfo

from grumble.ingest.bulk import USER_AGENT

API_URL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"
PAGE_SIZE = 10_000  # the API's largest page
LOOKBACK_DAYS = 30
NO_STATE = datetime(2011, 11, 1, tzinfo=UTC)  # before the CFPB's first complaint (Dec 2011)
PAUSE_SECONDS = 1.0  # between pages, to be polite to a public service

# The API's `_meta` block, minus its paging hints.
STATUS_FIELDS = (
    "last_updated",
    "last_indexed",
    "total_record_count",
    "is_data_stale",
    "has_data_issue",
    "license",
)


def http_client() -> httpx.Client:
    return httpx.Client(
        base_url=API_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=120,
        transport=httpx.HTTPTransport(retries=3),
    )


def fetch_pages(
    client: httpx.Client, received_from: str, pause: float = PAUSE_SECONDS
) -> Iterator[dict[str, Any]]:
    """Every page of complaints received on or after `received_from` (YYYY-MM-DD), newest first.

    Pages are chained with the API's `search_after` cursor (the sort key of the last hit), which
    stays correct while new complaints arrive, unlike page offsets.
    """
    params: dict[str, Any] = {
        "size": PAGE_SIZE,
        "date_received_min": received_from,
        "sort": "created_date_desc",
        "no_aggs": "true",
    }
    while True:
        response = client.get("", params=params)
        response.raise_for_status()
        page = response.json()
        yield page
        hits = page["hits"]["hits"]
        if len(hits) < PAGE_SIZE:
            return
        params["search_after"] = "_".join(str(v) for v in hits[-1]["sort"])
        time.sleep(pause)


def to_row(source: dict[str, Any]) -> dict[str, Any]:
    """One API hit as a typed row. Field names follow the API; types are made explicit."""
    return {
        **source,
        "complaint_id": int(source["complaint_id"]),
        "date_received": datetime.fromisoformat(source["date_received"]),
        "date_sent_to_company": datetime.fromisoformat(source["date_sent_to_company"]).date(),
    }


def source(client: httpx.Client, today: datetime | None = None, pause: float = PAUSE_SECONDS):
    """The dlt source: recent complaints (merged) and the API's status (appended)."""
    today = today or datetime.now(UTC)
    status: dict[str, Any] = {}

    @dlt.resource(name="complaints", primary_key="complaint_id", write_disposition="merge")
    def complaints(
        received=dlt.sources.incremental(  # noqa: B008 (dlt reads its cursor from the default)
            "date_received",
            # A fixed date before the first complaint: dlt treats the initial value as a floor on
            # every run, so it must never move (a moving floor would skip days after a gap).
            initial_value=NO_STATE,
            # dlt drops rows older than its start value; the lag lets the re-read lookback rows
            # through (seconds, for a datetime cursor).
            lag=LOOKBACK_DAYS * 24 * 3600,
        ),
    ) -> Iterator[dict[str, Any]]:
        # The window to ask for: the last 30 days on the first run; afterwards dlt's last value,
        # which (with a lag set) is already the newest complaint loaded minus 30 days. So a missed
        # day, or month, is caught up rather than skipped.
        mark = received.last_value or NO_STATE
        start = today - timedelta(days=LOOKBACK_DAYS) if mark == NO_STATE else mark
        received_from = start.date().isoformat()
        for page in fetch_pages(client, received_from, pause):
            if not status:
                meta = page.get("_meta", {})
                status.update({k: meta.get(k) for k in STATUS_FIELDS})
                status["received_from"] = received_from
            for hit in page["hits"]["hits"]:
                yield to_row(hit["_source"])

    @dlt.resource(
        name="api_status",
        write_disposition="append",
        # declared, so the table keeps its shape even when the API leaves a field out
        columns={
            "last_updated": {"data_type": "timestamp"},
            "last_indexed": {"data_type": "timestamp"},
            "total_record_count": {"data_type": "bigint"},
            "is_data_stale": {"data_type": "bool"},
            "has_data_issue": {"data_type": "bool"},
            "license": {"data_type": "text"},
            "received_from": {"data_type": "text"},
            "pulled_at": {"data_type": "timestamp"},
        },
    )
    def api_status() -> Iterator[dict[str, Any]]:
        # Runs after complaints (dlt extracts resources in order), so status is filled in.
        yield {**status, "pulled_at": datetime.now(UTC)}

    return complaints, api_status


def run(
    warehouse: Path,
    pipelines_dir: Path,
    client: httpx.Client | None = None,
    today: datetime | None = None,
    pause: float = PAUSE_SECONDS,
) -> LoadInfo:
    """Pull recent complaints into the warehouse's bronze_api schema."""
    pipeline = dlt.pipeline(
        pipeline_name="cfpb_api",
        destination=dlt.destinations.duckdb(str(warehouse)),
        dataset_name="bronze_api",
        pipelines_dir=str(pipelines_dir),
    )
    own_client = client is None
    client = client or http_client()
    try:
        return pipeline.run(source(client, today, pause))
    finally:
        if own_client:
            client.close()
