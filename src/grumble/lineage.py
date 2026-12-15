"""OpenLineage events from a dbt build (#67): which tables each model read and wrote, column by
column where the SQL can be parsed, with each table's description, columns and owner.

OpenLineage is an open standard for lineage events: a job (here a dbt model) ran, read these
datasets and wrote those. dbt's own integration (openlineage-dbt, Apache 2.0) reads a finished
build's manifest.json and run_results.json, so the build itself is untouched; this turns them
into events and sends them on:

- to a file (one JSON event per line) under <data>/lineage/ (`grumble lineage`);
- to OpenMetadata's OpenLineage endpoint (openmetadata.py; CI's openmetadata workflow).

Every dataset gets the namespace `duckdb://grumble` instead of the warehouse file's path, and the
data folder's path in compiled SQL becomes `<data>`, so events from any machine name the same
tables and carry no local folder names.

    uv run --group lineage grumble lineage
"""

from __future__ import annotations

import json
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


def relation(node: dict[str, Any]) -> str:
    """A dbt node's table as the events name it: database.schema.table."""
    return f"{node['database']}.{node['schema']}.{node.get('alias') or node['name']}"


def seed_inputs(project_dir: Path, target_path: Path) -> dict[str, list[tuple[str, list[str]]]]:
    """For each model that reads seeds: each seed's table and its columns ("name type"). The
    dbt integration leaves seeds out of a model's inputs, so a model built only from a seed
    (dim_product) would have no lineage. The columns come from dbt's catalog (docs generate)
    when there is one, else from the seed file's header."""
    manifest = json.loads((target_path / "manifest.json").read_text())
    catalog_file = target_path / "catalog.json"
    catalog = json.loads(catalog_file.read_text())["nodes"] if catalog_file.is_file() else {}
    seeds = {uid: n for uid, n in manifest["nodes"].items() if n["resource_type"] == "seed"}

    def columns(uid: str) -> list[str]:
        if uid in catalog:
            return [f"{c['name']} {c['type']}" for c in catalog[uid]["columns"].values()]
        header = (project_dir / seeds[uid]["original_file_path"]).open().readline()
        return [name.strip() for name in header.strip().split(",")]

    found: dict[str, list[tuple[str, list[str]]]] = {}
    for node in manifest["nodes"].values():
        if node["resource_type"] != "model":
            continue
        read = [uid for uid in node["depends_on"]["nodes"] if uid in seeds]
        if read:
            found[relation(node)] = [(relation(seeds[uid]), columns(uid)) for uid in read]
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
    from openlineage.client.event_v2 import InputDataset
    from openlineage.client.facet_v2 import ownership_dataset, schema_dataset

    folder = str(data_dir.resolve())
    owned = owners(target_path)
    seeded = seed_inputs(project_dir, target_path)
    for event in events:
        output = (event.outputs or [None])[0]
        if output is not None and output.name in seeded:
            known = {d.name for d in event.inputs or []}
            added = [
                InputDataset(
                    namespace=NAMESPACE,
                    name=name,
                    facets={
                        "schema": schema_dataset.SchemaDatasetFacet(
                            fields=[
                                schema_dataset.SchemaDatasetFacetFields(
                                    name=c.split(" ", 1)[0],
                                    type=c.split(" ", 1)[1] if " " in c else None,
                                )
                                for c in cols
                            ]
                        )
                    },
                )
                for name, cols in seeded[output.name]
                if name not in known
            ]
            object.__setattr__(event, "inputs", [*(event.inputs or []), *added])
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


def to_json(event: Any) -> dict[str, Any]:
    """An event as plain JSON, as the OpenLineage spec writes it."""
    from openlineage.client.serde import Serde

    return json.loads(Serde.to_json(event))


def emit(events: Iterable[Any], data_dir: Path) -> Path:
    """Write the events to a new file under <data>/lineage, one JSON event per line."""
    folder = data_dir / "lineage"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"dbt-{datetime.now(UTC):%Y%m%dT%H%M%S}.jsonl"
    with path.open("a") as out:
        for event in events:
            out.write(json.dumps(to_json(event)) + "\n")
    return path


def read(path: Path) -> list[dict[str, Any]]:
    """Events written to a file, as plain JSON."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
