"""Replay each copy's complaint changes as Kafka events, and count complaints per company from
them as a stream (#68).

The warehouse already knows what changed between copies of the CFPB's bulk file
(silver.stg_complaint_changes: added, changed, removed). This publishes those changes to a Kafka
topic, the way a change-data-capture tool such as Debezium would: one event per complaint, with
its company before and after the change. A streaming job reads the topic and keeps a running count
of complaints per company. At the end of each copy it saves the counts, and `check` compares every
saved copy with the batch answer, the count per company in silver.complaints_as_of(day).

- **Broker.** Redpanda, which speaks the Kafka protocol, runs as an ordinary process on 127.0.0.1
  (`scripts/stream-install.sh`, `grumble stream up`). Its data lives in $GRUMBLE_STREAM_HOME.
- **Whole copies only.** Each copy is published in one Kafka transaction, closed by a `copy_end`
  event. The job reads committed messages only, so a publish that dies halfway leaves nothing
  behind, and publishing again sends only the copies the topic doesn't have.
- **No double counting.** The job keeps its counts and the offset it has read up to in one DuckDB
  file, and saves both in the same transaction. Stopped at any point, it picks up where the saved
  offset says, so nothing is counted twice or missed.
- **One partition.** Every event goes to one partition, so the job sees them in order and a
  `copy_end` event marks the end of its copy for certain. Scaling out would mean partitioning by
  company (docs/streaming.md).
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import httpx

TOPIC = "complaint-changes"
DEFAULT_PORT_BASE = 18310
BATCH = 50_000  # messages the job reads, and saves, at a time
TRANSACTION_TIMEOUT_MS = 15 * 60 * 1000  # the first copy is about 12 million events


def home() -> Path:
    default = Path.home() / ".local" / "share" / "grumble" / "stream"
    return Path(os.environ.get("GRUMBLE_STREAM_HOME", default))


@dataclass(frozen=True)
class Ports:
    """The broker's ports, from one base (GRUMBLE_STREAM_PORT_BASE), so the tests' broker can run
    beside the dev one."""

    base: int

    @classmethod
    def from_env(cls) -> Ports:
        return cls(int(os.environ.get("GRUMBLE_STREAM_PORT_BASE", DEFAULT_PORT_BASE)))

    @property
    def kafka(self) -> int:
        return self.base

    @property
    def admin(self) -> int:
        return self.base + 1

    @property
    def rpc(self) -> int:
        return self.base + 2


def bootstrap(ports: Ports | None = None) -> str:
    return f"127.0.0.1:{(ports or Ports.from_env()).kafka}"


# the broker


def _redpanda() -> Path:
    return home() / "redpanda" / "opt" / "redpanda"


def _pid() -> int | None:
    path = home() / "run" / "redpanda.pid"
    if not path.exists():
        return None
    pid = int(path.read_text())
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    return pid


def _config(ports: Ports) -> Path:
    """The broker's settings: one node, 127.0.0.1 only. The bootstrap file sets cluster settings
    on the first start: topics only by name, and no usage reports sent to Redpanda."""
    conf = home() / "conf"
    conf.mkdir(parents=True, exist_ok=True)
    node = {
        "redpanda": {
            "data_directory": str(home() / "data"),
            "empty_seed_starts_cluster": True,
            "seed_servers": [],
            "rpc_server": {"address": "127.0.0.1", "port": ports.rpc},
            "advertised_rpc_api": {"address": "127.0.0.1", "port": ports.rpc},
            "kafka_api": [{"address": "127.0.0.1", "port": ports.kafka}],
            "advertised_kafka_api": [{"address": "127.0.0.1", "port": ports.kafka}],
            "admin": [{"address": "127.0.0.1", "port": ports.admin}],
            "developer_mode": True,
        }
    }
    cluster = {
        "enable_metrics_reporter": False,
        "auto_create_topics_enabled": False,
        "transaction_max_timeout_ms": TRANSACTION_TIMEOUT_MS,
    }
    # JSON is valid YAML, so no YAML writer is needed
    (conf / "redpanda.yaml").write_text(json.dumps(node, indent=1))
    (conf / ".bootstrap.yaml").write_text(json.dumps(cluster, indent=1))
    return conf / "redpanda.yaml"


def _ready(ports: Ports) -> bool:
    with contextlib.suppress(httpx.HTTPError):
        reply = httpx.get(f"http://127.0.0.1:{ports.admin}/v1/status/ready", timeout=2)
        return reply.is_success and reply.json().get("status") == "ready"
    return False


def up() -> dict[str, Any]:
    """Start the broker if it isn't running and create the topic if it's missing; safe to rerun."""
    ports = Ports.from_env()
    if not _pid() and _ready(ports):
        raise RuntimeError(f"another broker is already using port {ports.admin}; stop it first")
    if not _pid():
        binary = _redpanda() / "libexec" / "redpanda"
        if not binary.exists():
            raise RuntimeError("Redpanda isn't installed: run scripts/stream-install.sh")
        (home() / "data").mkdir(parents=True, exist_ok=True)
        (home() / "run").mkdir(parents=True, exist_ok=True)
        (home() / "logs").mkdir(parents=True, exist_ok=True)
        args = [
            str(_redpanda() / "lib" / "ld.so"),  # the package's own loader and libraries
            "--library-path", str(_redpanda() / "lib"),
            str(binary),
            "--redpanda-cfg", str(_config(ports)),
            "--smp", "1", "--memory", "1G", "--reserve-memory", "0M", "--overprovisioned",
            "--default-log-level", "warn",
        ]  # fmt: skip
        with (home() / "logs" / "redpanda.log").open("a") as log:
            process = subprocess.Popen(
                args, stdout=log, stderr=subprocess.STDOUT, cwd=home(), start_new_session=True
            )
        (home() / "run" / "redpanda.pid").write_text(str(process.pid))
    deadline = time.monotonic() + 60
    while not _ready(ports):
        if time.monotonic() > deadline:
            raise RuntimeError(f"Redpanda did not start: see {home() / 'logs'}")
        time.sleep(0.5)
    _topic(ports)
    return status()


def _topic(ports: Ports) -> None:
    from confluent_kafka.admin import AdminClient, NewTopic

    admin = AdminClient({"bootstrap.servers": bootstrap(ports)})
    if TOPIC in admin.list_topics(timeout=10).topics:
        return
    # one partition (order); kept forever, so the topic can be replayed from the start
    topic = NewTopic(TOPIC, num_partitions=1, replication_factor=1, config={"retention.ms": "-1"})
    for created in admin.create_topics([topic]).values():
        created.result()


def down() -> None:
    """Stop the broker (only one `up` started)."""
    pid = _pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(120):
            if not _pid():
                break
            time.sleep(0.25)
    (home() / "run" / "redpanda.pid").unlink(missing_ok=True)


def status() -> dict[str, Any]:
    ports = Ports.from_env()
    ready = _ready(ports)
    return {
        "home": str(home()),
        "broker": bootstrap(ports) if ready else None,
        "topic": TOPIC,
        "copies_published": [str(d) for d in published()] if ready else None,
        "counted_to": counted_to() if ready else None,
    }


# publishing


def _consumer(ports: Ports | None = None) -> Any:
    from confluent_kafka import Consumer

    return Consumer(
        {
            "bootstrap.servers": bootstrap(ports),
            "group.id": "grumble-counts",  # required by the client; offsets are kept in DuckDB
            "enable.auto.commit": False,
            "isolation.level": "read_committed",  # whole copies only
            "auto.offset.reset": "earliest",
        }
    )


def _end(consumer: Any) -> int:
    """The offset after the last committed message (later ones belong to an open transaction)."""
    from confluent_kafka import TopicPartition

    _, high = consumer.get_watermark_offsets(TopicPartition(TOPIC, 0), timeout=10, cached=False)
    return high


def published() -> list[date]:
    """The copies the topic holds, from its `copy_end` events, oldest first."""
    from confluent_kafka import TopicPartition

    consumer = _consumer()
    try:
        end = _end(consumer)
        consumer.assign([TopicPartition(TOPIC, 0, 0)])
        found: list[date] = []
        while end and consumer.position([TopicPartition(TOPIC, 0)])[0].offset < end:
            batch = consumer.consume(BATCH, timeout=2)
            if not batch:
                break
            for message in batch:
                if message.error() is None and b'"copy_end"' in message.value():
                    found.append(date.fromisoformat(json.loads(message.value())["copy"]))
        return found
    finally:
        consumer.close()


def copies(warehouse: Path) -> list[date]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        rows = con.execute("select snapshot_date from silver.stg_copies order by 1").fetchall()
    return [r[0] for r in rows]


def changes(con: duckdb.DuckDBPyConnection, day: date, before: date | None) -> Iterator[tuple]:
    """One copy's changes: complaint id, change, the company now, and the company in the copy
    before (none for an added complaint, or in the first copy, where complaints_as_of(NULL) is
    empty). A removed complaint has no company now."""
    reader = con.execute(
        """
        with previous as (select complaint_id, company from silver.complaints_as_of(?::date))
        select c.complaint_id, c.change, c.company, p.company as previous_company
        from silver.stg_complaint_changes c
        left join previous p on c.change != 'added' and p.complaint_id = c.complaint_id
        where c.snapshot_date = ?
        order by c.complaint_id
        """,
        [before, day],
    )
    while rows := reader.fetchmany(100_000):
        yield from rows


def _send(producer: Any, key: str, value: str) -> None:
    """Queue one message; when the client's queue is full, wait for deliveries and try again."""
    while True:
        try:
            producer.produce(TOPIC, key=key, value=value)
            return
        except BufferError:
            producer.poll(0.5)


def publish(warehouse: Path) -> list[dict[str, Any]]:
    """Publish every copy the topic doesn't hold yet, oldest first, each in one transaction."""
    from confluent_kafka import Producer

    done = set(published())
    days = copies(warehouse)
    producer = Producer(
        {
            "bootstrap.servers": bootstrap(),
            "transactional.id": "grumble-replay",
            "transaction.timeout.ms": TRANSACTION_TIMEOUT_MS,
            "linger.ms": 50,
            "queue.buffering.max.messages": 1_000_000,
            "compression.type": "zstd",
        }
    )
    producer.init_transactions()
    sent = []
    with duckdb.connect(str(warehouse), read_only=True) as con:
        for i, day in enumerate(days):
            if day in done:
                continue
            if any(later in done for later in days[i + 1 :]):
                raise RuntimeError(f"the topic has a later copy than {day}: replay from scratch")
            before = days[i - 1] if i else None
            started = time.monotonic()
            producer.begin_transaction()
            n = 0
            for complaint_id, change, company, previous in changes(con, day, before):
                event = {
                    "copy": str(day),
                    "complaint_id": complaint_id,
                    "change": change,
                    "company": company,
                    "previous_company": previous,
                }
                _send(producer, str(complaint_id), json.dumps(event))
                n += 1
            (total,) = _one(con, "select count(*) from silver.complaints_as_of(?)", [day])
            end = {"copy": str(day), "change": "copy_end", "events": n, "complaints": total}
            _send(producer, "copy_end", json.dumps(end))
            producer.commit_transaction()
            seconds = round(time.monotonic() - started, 1)
            sent.append({"copy": str(day), "events": n, "seconds": seconds})
    return sent


# the streaming job


def _state() -> duckdb.DuckDBPyConnection:
    """The job's state: running counts, the next offset to read, and the counts at each copy."""
    (home() / "state").mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(home() / "state" / "counts.duckdb"))
    con.execute("create table if not exists counts (company varchar, complaints bigint)")
    con.execute("create table if not exists position (next_offset bigint)")
    con.execute(
        "create table if not exists checkpoints (copy date, company varchar, complaints bigint)"
    )
    if _one(con, "select count(*) from position") == (0,):
        con.execute("insert into position values (0)")
    return con


def _one(con: duckdb.DuckDBPyConnection, sql: str, params: Any = None) -> tuple[Any, ...]:
    """The single row a query returns."""
    row = con.execute(sql, params).fetchone()
    assert row is not None, sql
    return row


def counted_to() -> str | None:
    """The newest copy the job has finished counting."""
    with _state() as con:
        row = con.execute("select max(copy)::varchar from checkpoints").fetchone()
    return row[0] if row else None


def _apply(con: duckdb.DuckDBPyConnection, deltas: Counter[str | None]) -> None:
    """Add a batch's changes to the running counts (a company that reaches 0 is dropped)."""
    rows = [(company, n) for company, n in deltas.items() if n]
    if not rows:
        return
    con.execute("create or replace temp table deltas (company varchar, complaints bigint)")
    con.executemany("insert into deltas values (?, ?)", rows)
    con.execute(
        """
        create or replace table counts as
        select company, sum(complaints)::bigint as complaints
        from (select * from counts union all select * from deltas)
        group by company
        having sum(complaints) != 0
        """
    )


def delta(event: dict[str, Any]) -> Counter[str | None]:
    """What one change event does to the counts per company."""
    change, now, before = event["change"], event["company"], event["previous_company"]
    if change == "added":
        return Counter({now: 1})
    if change == "removed":
        return Counter({before: -1})
    if change == "changed" and now != before:  # the complaint moved to another company
        return Counter({before: -1, now: 1})
    return Counter()  # changed something other than the company


def count(follow: bool = False, limit: int | None = None) -> dict[str, Any]:
    """Read the topic from the saved offset and keep the counts per company up to date.

    Each batch's counts and the next offset are saved in one transaction. At a `copy_end` event the
    counts are saved for that copy. Stops at the end of the topic, unless `follow`, which waits
    for more. `limit` stops after about that many messages (the tests use it to stop halfway)."""
    from confluent_kafka import TopicPartition

    state = _state()
    consumer = _consumer()
    read = 0
    try:
        (start,) = _one(state, "select next_offset from position")
        consumer.assign([TopicPartition(TOPIC, 0, start)])
        while limit is None or read < limit:
            batch = consumer.consume(BATCH if limit is None else min(BATCH, limit - read), 2)
            if not batch:
                end = _end(consumer)
                position = consumer.position([TopicPartition(TOPIC, 0)])[0].offset
                if not follow and (position < 0 or position >= end):
                    break
                continue
            state.begin()
            deltas: Counter[str | None] = Counter()
            for message in batch:
                if message.error() is not None:
                    raise RuntimeError(str(message.error()))
                event = json.loads(message.value())
                change = event["change"]
                if change == "copy_end":
                    _apply(state, deltas)
                    deltas.clear()
                    (held,) = _one(state, "select coalesce(sum(complaints), 0) from counts")
                    if held != event["complaints"]:
                        copy, has = event["copy"], event["complaints"]
                        raise RuntimeError(f"copy {copy}: counted {held}, the copy has {has}")
                    state.execute(
                        "insert into checkpoints select ?::date, company, complaints from counts",
                        [event["copy"]],
                    )
                else:
                    deltas.update(delta(event))
            _apply(state, deltas)
            state.execute("update position set next_offset = ?", [batch[-1].offset() + 1])
            state.commit()
            read += len(batch)
        return {"read": read, "counted_to": _newest(state)}
    finally:
        consumer.close()
        state.close()


def _newest(state: duckdb.DuckDBPyConnection) -> str | None:
    row = state.execute("select max(copy)::varchar from checkpoints").fetchone()
    return row[0] if row else None


def top(n: int = 10) -> list[tuple[str, int]]:
    """The live counts: the n companies with the most complaints now."""
    with _state() as con:
        return con.execute(
            "select company, complaints from counts order by complaints desc limit ?", [n]
        ).fetchall()


def check(warehouse: Path) -> list[dict[str, Any]]:
    """Each copy the job saved, against the batch count per company for that copy."""
    with _state() as state:
        saved = state.execute(
            "select copy, company, complaints from checkpoints order by copy"
        ).fetchall()
    results = []
    with duckdb.connect(str(warehouse), read_only=True) as con:
        con.execute("create temp table stream (copy date, company varchar, complaints bigint)")
        con.executemany("insert into stream values (?, ?, ?)", saved)
        for (day,) in con.execute("select distinct copy from stream order by 1").fetchall():
            con.execute(
                """
                create or replace temp table batch as
                select company, count(*) as complaints
                from silver.complaints_as_of(?) group by company
                """,
                [day],
            )
            (differences,) = _one(
                con,
                """
                select count(*) from (
                    (select company, complaints from stream where copy = $day
                     except all select company, complaints from batch)
                    union all
                    (select company, complaints from batch
                     except all select company, complaints from stream where copy = $day)
                )
                """,
                {"day": day},
            )
            companies, complaints = _one(con, "select count(*), sum(complaints) from batch")
            results.append(
                {
                    "copy": str(day),
                    "companies": companies,
                    "complaints": complaints,
                    "differences": differences,
                }
            )
    return results


def reset() -> None:
    """Forget the job's state, so the next `count` reads the topic from the start."""
    (home() / "state" / "counts.duckdb").unlink(missing_ok=True)
