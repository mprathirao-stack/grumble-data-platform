"""OpenLineage events from a dbt build (#67): which tables each model read and wrote, column by
column where the SQL can be parsed, with each table's description, columns and owner.

OpenLineage is an open standard for lineage events: a job (here a dbt model) ran, read these
datasets and wrote those. dbt's own integration (openlineage-dbt, Apache 2.0) reads a finished
build's manifest.json and run_results.json, so the build itself is untouched; this turns them
into events and sends them on:

- to a file (one JSON event per line) under <data>/lineage/ by default;
- to OpenMetadata's OpenLineage endpoint when GRUMBLE_OPENMETADATA_URL and
  GRUMBLE_OPENMETADATA_TOKEN are set (openmetadata.py; CI's openmetadata job).

Every dataset gets the namespace `duckdb://grumble` instead of the warehouse file's path, and the
data folder's path in compiled SQL becomes `<data>`, so events from any machine name the same
tables and carry no local folder names.

    uv run --group lineage grumble lineage
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

NAMESPACE = "duckdb://grumble"
JOB_NAMESPACE = "grumble"
PRODUCER = "https://github.com/mprathirao-stack/grumble-data-platform"


def spec(node: dict[str, Any]) -> dict[str, Any]:
    """A model's table spec from its dbt meta (grain, owner, freshness, used by; table-specs.md)."""
    meta = node.get("meta") or node.get("config", {}).get("meta") or {}
    return meta.get("spec") or {}


def owners(target_path: Path) -> dict[str, str]:
    """Each model's owner from its spec, by the name the events give its table (db.schema.table)."""
    manifest = json.loads((target_path / "manifest.json").read_text())
    found = {}
    for node in manifest["nodes"].values():
        owner = spec(node).get("owner")
        if owner:
            found[f"{node['database']}.{node['schema']}.{node['alias'] or node['name']}"] = owner
    return found


def dbt_events(project_dir: Path, target_path: Path, data_dir: Path) -> list[Any]:
    """START and COMPLETE (or FAIL) events for every model, seed and test result of the last dbt
    build whose artifacts are in target_path. The data folder's path, which the compiled SQL of
    models reading the lake contains, is replaced by `<data>`."""
    from openlineage.common.provider.dbt.local import DbtLocalArtifactProcessor

    processor = DbtLocalArtifactProcessor(
        project_dir=str(project_dir),
        profile_name="grumble",
        target_path=str(target_path),
        producer=PRODUCER,
        job_namespace=JOB_NAMESPACE,
        skip_errors=True,  # a node it can't read is left out, not the whole build
    )
    processor.dbt_command_line = ["dbt", "build"]
    parsed = processor.parse()
    events = [*parsed.starts, *parsed.completes, *parsed.fails]
    from openlineage.client.facet_v2 import ownership_dataset

    folder = str(data_dir.resolve())
    owned = owners(target_path)
    for event in events:
        sql: Any = (event.job.facets or {}).get("sql")
        if sql is not None and folder in sql.query:
            object.__setattr__(sql, "query", sql.query.replace(folder, "<data>"))
        for dataset in event.outputs or []:
            facets = dataset.facets if dataset.facets is not None else {}
            if dataset.name in owned and "ownership" not in facets:
                owner = ownership_dataset.Owner(name=owned[dataset.name])
                facets["ownership"] = ownership_dataset.OwnershipDatasetFacet(owners=[owner])
                object.__setattr__(dataset, "facets", facets)
        for dataset in [*(event.inputs or []), *(event.outputs or [])]:
            object.__setattr__(dataset, "namespace", NAMESPACE)
            lineage: Any = (dataset.facets or {}).get("columnLineage")
            for field in lineage.fields.values() if lineage else []:
                for source in field.inputFields:
                    object.__setattr__(source, "namespace", NAMESPACE)
    return events


def summary(events: Iterable[Any]) -> dict[str, int]:
    """How many runs completed, failed, and wrote a table with column-level lineage."""
    events = list(events)
    completes = [e for e in events if str(e.eventType).endswith("COMPLETE")]
    with_columns = [
        e for e in completes if any("columnLineage" in (o.facets or {}) for o in e.outputs or [])
    ]
    return {
        "events": len(events),
        "completed": len(completes),
        "failed": sum(str(e.eventType).endswith("FAIL") for e in events),
        "with_column_lineage": len(with_columns),
    }


def client(data_dir: Path) -> tuple[Any, str]:
    """An OpenLineage client, and where it sends events: OpenMetadata when configured, else a
    file under <data>/lineage."""
    from openlineage.client import OpenLineageClient
    from openlineage.client.transport.file import FileConfig, FileTransport
    from openlineage.client.transport.http import ApiKeyTokenProvider, HttpConfig, HttpTransport

    url = os.environ.get("GRUMBLE_OPENMETADATA_URL")
    token = os.environ.get("GRUMBLE_OPENMETADATA_TOKEN")
    if url and token:
        config = HttpConfig(
            url=url,
            endpoint="api/v1/openlineage/lineage",
            auth=ApiKeyTokenProvider({"apiKey": token}),
        )
        return OpenLineageClient(transport=HttpTransport(config)), url
    folder = data_dir / "lineage"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"dbt-{datetime.now(UTC):%Y%m%dT%H%M%S}.jsonl"
    transport = FileTransport(FileConfig(log_file_path=str(path), append=True))
    return OpenLineageClient(transport=transport), str(path)


def emit(events: Iterable[Any], data_dir: Path) -> str:
    """Send the events; returns where they went."""
    sender, where = client(data_dir)
    for event in events:
        sender.emit(event)
    return where


def read(path: Path) -> list[dict[str, Any]]:
    """Events written to a file, as plain JSON."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
