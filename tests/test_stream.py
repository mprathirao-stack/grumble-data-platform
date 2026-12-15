"""Each copy's changes, replayed through Kafka and counted as a stream, give the batch counts (#68).

The end-to-end tests start their own Redpanda broker in a temporary folder, on ports beside the
default ones. They build the two fixture copies, publish their changes, run the streaming job, and
compare its counts per company for each copy with the warehouse's. They need the broker from
scripts/stream-install.sh and the `stream` dependency group; CI's stream job has both and sets
GRUMBLE_REQUIRE_STREAM, so there they can't be skipped.
"""

import importlib.util
import json
import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from grumble import stream
from grumble.sample import EARLIER, TODAY, dbt_build, land

TEST_PORT_BASE = "18410"


def test_every_port_is_different():
    ports = stream.Ports(18310)
    assert len({ports.kafka, ports.admin, ports.rpc}) == 3


def event(change: str, company: str | None, before: str | None) -> dict:
    return {"change": change, "company": company, "previous_company": before}


def test_each_change_moves_the_counts():
    assert stream.delta(event("added", "Acme", None)) == Counter({"Acme": 1})
    assert stream.delta(event("removed", None, "Acme")) == Counter({"Acme": -1})
    assert stream.delta(event("changed", "Rex Bank", "Acme")) == Counter(
        {"Acme": -1, "Rex Bank": 1}
    )
    # a change to something other than the company leaves the counts alone
    assert stream.delta(event("changed", "Acme", "Acme")) == Counter()


def installed() -> bool:
    binary = stream.home() / "redpanda" / "opt" / "redpanda" / "libexec" / "redpanda"
    return binary.exists() and importlib.util.find_spec("confluent_kafka") is not None


@pytest.fixture(scope="module")
def running(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A broker of the tests' own, using the installed Redpanda."""
    if not installed():
        assert not os.environ.get("GRUMBLE_REQUIRE_STREAM"), "the broker must run here"
        pytest.skip("needs scripts/stream-install.sh and uv sync --group stream (CI's stream job)")
    own = tmp_path_factory.mktemp("stream")
    (own / "redpanda").symlink_to(stream.home() / "redpanda")
    saved = {k: os.environ.get(k) for k in ("GRUMBLE_STREAM_HOME", "GRUMBLE_STREAM_PORT_BASE")}
    os.environ["GRUMBLE_STREAM_HOME"] = str(own)
    os.environ["GRUMBLE_STREAM_PORT_BASE"] = TEST_PORT_BASE
    try:
        stream.up()
        yield own
    finally:
        stream.down()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@pytest.fixture(scope="module")
def warehouse(running: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The fixture copies built, and their changes published."""
    root = tmp_path_factory.mktemp("built")
    data = root / "data"
    land(data, EARLIER, "2026-11-25")
    land(data, TODAY, "2026-12-09")
    dbt_build(data, root / "target", root / "logs")
    sent = stream.publish(data / "warehouse.duckdb")
    assert [s["copy"] for s in sent] == ["2026-11-25", "2026-12-09"]
    return data / "warehouse.duckdb"


def test_the_stream_counts_match_the_batch_ones_for_every_copy(warehouse: Path):
    stream.reset()
    stream.count()
    results = stream.check(warehouse)
    assert [r["copy"] for r in results] == ["2026-11-25", "2026-12-09"]
    assert all(r["differences"] == 0 for r in results), results
    assert all(r["complaints"] > 0 for r in results)


def test_publishing_again_sends_nothing(warehouse: Path):
    assert stream.publish(warehouse) == []
    assert [str(d) for d in stream.published()] == ["2026-11-25", "2026-12-09"]


def test_a_job_stopped_halfway_picks_up_where_it_saved(warehouse: Path):
    stream.reset()
    with duckdb.connect(str(warehouse), read_only=True) as con:
        row = con.execute(
            "select count(*) from silver.stg_complaint_changes where snapshot_date = '2026-11-25'"
        ).fetchone()
    assert row is not None
    half = row[0] // 2
    assert half > 0
    first = stream.count(limit=half)  # stops partway into the first copy
    assert first["read"] == half
    assert first["counted_to"] is None
    stream.count()  # a new run carries on from the saved offset
    results = stream.check(warehouse)
    assert all(r["differences"] == 0 for r in results), results
    assert sum(n for _, n in stream.top(n=10**6)) == results[-1]["complaints"]


def test_a_copy_left_unfinished_is_never_read(warehouse: Path):
    from confluent_kafka import Producer

    producer = Producer(
        {"bootstrap.servers": stream.bootstrap(), "transactional.id": "grumble-test-abort"}
    )
    producer.init_transactions()
    producer.begin_transaction()
    stray = {"copy": "2026-12-10", "complaint_id": 1, "change": "added", "company": "Acme",
             "previous_company": None}  # fmt: skip
    producer.produce(stream.TOPIC, key="1", value=json.dumps(stray))
    producer.abort_transaction()  # as if the publish had died halfway
    before = stream.top(n=10**6)
    assert stream.count()["counted_to"] == "2026-12-09"
    assert stream.top(n=10**6) == before
    assert "2026-12-10" not in [str(d) for d in stream.published()]
