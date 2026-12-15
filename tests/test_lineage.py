"""OpenLineage events from a dbt build of the fixture (#67)."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from grumble.sample import EARLIER, ROOT, TODAY, dbt_build, land

pytestmark = pytest.mark.skipif(
    not importlib.util.find_spec("openlineage"), reason="needs uv sync --group lineage"
)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("lineage")
    data = root / "data"
    land(data, EARLIER, "2026-11-25")
    land(data, TODAY, "2026-12-09")
    dbt_build(data, root / "target", root / "logs")
    return data, root / "target"


@pytest.fixture(scope="module")
def events(built: tuple[Path, Path]) -> list:
    from grumble import lineage

    data, target = built
    return lineage.dbt_events(ROOT / "transform", target, data)


def by_table(events: list) -> dict[str, Any]:
    return {
        e.outputs[0].name: e for e in events if str(e.eventType).endswith("COMPLETE") and e.outputs
    }


def test_every_model_ran_and_completed(built: tuple[Path, Path], events: list):
    _, target = built
    manifest = json.loads((target / "manifest.json").read_text())
    models = {
        f"{n['database']}.{n['schema']}.{n['alias'] or n['name']}"
        for n in manifest["nodes"].values()
        if n["resource_type"] == "model" and n["config"]["materialized"] != "ephemeral"
    }
    assert models <= set(by_table(events))
    assert not [e for e in events if str(e.eventType).endswith("FAIL")]


def test_the_history_model_reads_the_two_silver_tables(events: list):
    history = by_table(events)["warehouse.gold.dim_complaint_history"]
    assert {i.name for i in history.inputs} == {
        "warehouse.silver.stg_complaint_changes",
        "warehouse.silver.stg_copies",
    }


def test_namespaces_and_sql_carry_no_local_paths(built: tuple[Path, Path], events: list):
    from openlineage.client.serde import Serde

    from grumble import lineage

    data, _ = built
    text = "".join(Serde.to_json(e) for e in events)
    assert str(data.resolve()) not in text
    assert "<data>" in text  # the lake's path in compiled SQL was replaced
    namespaces = {d.namespace for e in events for d in [*(e.inputs or []), *(e.outputs or [])]}
    assert namespaces == {lineage.NAMESPACE}


def test_some_tables_have_column_lineage_and_marts_have_their_owner(events: list):
    from grumble import lineage

    found = lineage.summary(events)
    assert found["with_column_lineage"] > 0
    owners = {
        name: [o.name for o in e.outputs[0].facets["ownership"].owners]
        for name, e in by_table(events).items()
        if "ownership" in (e.outputs[0].facets or {})
    }
    assert owners.get("warehouse.gold.dim_product") == ["Grumble maintainers"]


def test_events_go_to_a_file(built: tuple[Path, Path], events: list, tmp_path: Path):
    from grumble import lineage

    where = lineage.emit(events, tmp_path)
    assert where.parent == tmp_path / "lineage"
    assert len(lineage.read(where)) == len(events)


def test_events_trimmed_for_openmetadata_keep_only_its_fields(events: list):
    from grumble import lineage, openmetadata

    allowed = {"eventTime", "producer", "schemaURL", "eventType", "run", "job", "inputs", "outputs"}
    trimmed = [openmetadata.trim(lineage.to_json(e)) for e in events]
    assert all(set(t) <= allowed for t in trimmed)
    assert all(set(t["run"]) == {"runId"} for t in trimmed)
    outputs = [d for t in trimmed for d in t["outputs"]]
    assert outputs
    assert all(
        set(d["facets"]) <= {"schema", "documentation", "ownership", "columnLineage"}
        for d in outputs
    )
    sources = [
        source
        for d in outputs
        for field in d["facets"].get("columnLineage", {}).get("fields", {}).values()
        for source in field["inputFields"]
    ]
    assert sources
    assert all(set(source) == {"namespace", "name", "field"} for source in sources)
    assert all(f.get("type") for d in outputs for f in d["facets"]["schema"]["fields"])


def test_every_source_has_columns_for_the_catalog(built: tuple[Path, Path]):
    from grumble import openmetadata

    data, target = built
    manifest = json.loads((target / "manifest.json").read_text())
    found = openmetadata.source_columns(manifest, data / "warehouse.duckdb")
    sources = {f"{s['database']}.{s['schema']}.{s['name']}" for s in manifest["sources"].values()}
    assert set(found) == sources
    assert all(found.values())


def test_a_model_built_from_a_seed_reads_it(events: list):
    product = by_table(events)["warehouse.gold.dim_product"]
    inputs = {d.name: d for d in product.inputs}
    assert "warehouse.reference.product_families" in inputs
    fields = inputs["warehouse.reference.product_families"].facets["schema"].fields
    assert "product_family" in {f.name for f in fields}
