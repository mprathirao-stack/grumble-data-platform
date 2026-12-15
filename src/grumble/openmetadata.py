"""Load a dbt build's tables, specs, owners and lineage into OpenMetadata (#67). CI only.

OpenMetadata (Apache 2.0) is an open-source data catalog: a searchable list of every table, with
its description, columns, owner and lineage. Its server runs on Java with a search engine beside
it, so it runs only in CI (the openmetadata workflow, decision D46); nothing Java runs locally.

    python -m grumble.openmetadata --url http://localhost:8585 --target <dbt target> --data <dir>

1. **Prepare.** Sign in as the quickstart's admin and create what the events need: the team that
   owns the tables, a database service `grumble`, and the OpenLineage settings that map the
   events' namespace (`duckdb://grumble`) to that service and let OpenMetadata create the tables
   the events describe.
2. **Lineage.** Send the build's OpenLineage events (lineage.py) to OpenMetadata's OpenLineage
   endpoint. Each COMPLETE event creates the tables it names, with their columns, and the lineage
   edges between them, column by column where dbt's SQL could be parsed.
3. **Specs.** Set each table's description with its spec under it (grain, freshness, owner, the
   pages that use it), its columns' descriptions and its owning team, from dbt's manifest.
4. **Check.** Read the catalog back: every model is a table, the marts have their owner, and some
   tables have column-level lineage. The counts are printed as JSON.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from grumble import lineage

SERVICE = "grumble"
TEAM = "grumble-maintainers"
TEAM_NAME = "Grumble maintainers"  # the owner the models' specs name
ADMIN = ("admin@open-metadata.org", "admin")  # the quickstart's own default sign-in
# a table's name -> its columns' names and types
type Columns = dict[str, list[dict[str, str]]]


def spec_text(spec: dict[str, Any]) -> str:
    """A table's spec as a few Markdown lines under its description."""
    lines = []
    for key, label in (("grain", "Grain"), ("freshness", "Freshness"), ("owner", "Owner")):
        if spec.get(key):
            lines.append(f"- **{label}:** {spec[key]}")
    if spec.get("used_by"):
        lines.append("- **Used by:** " + "; ".join(spec["used_by"]))
    return "\n\n**Spec**\n\n" + "\n".join(lines) if lines else ""


def _pick(facet: dict[str, Any] | None, keys: tuple[str, ...]) -> dict[str, Any] | None:
    if not facet:
        return None
    kept = {k: facet[k] for k in ("_producer", "_schemaURL", *keys) if k in facet}
    return kept or None


def _dataset_facets(facets: dict[str, Any], output: bool) -> dict[str, Any]:
    kept: dict[str, Any] = {}
    if schema := facets.get("schema"):
        fields = [
            {"name": f["name"], "type": f.get("type") or "unknown"}
            | ({"description": f["description"]} if f.get("description") else {})
            for f in schema.get("fields", [])
        ]
        kept["schema"] = {**(_pick(schema, ()) or {}), "fields": fields}
    if documentation := _pick(facets.get("documentation"), ("description",)):
        kept["documentation"] = documentation
    if ownership := facets.get("ownership"):
        owners = [{"name": o["name"]} for o in ownership.get("owners", [])]
        kept["ownership"] = {**(_pick(ownership, ()) or {}), "owners": owners}
    if output and (lineage_facet := facets.get("columnLineage")):
        fields = {
            column: {
                "inputFields": [
                    {k: source[k] for k in ("namespace", "name", "field")}
                    for source in detail.get("inputFields", [])
                ],
            }
            for column, detail in lineage_facet.get("fields", {}).items()
        }
        kept["columnLineage"] = {**(_pick(lineage_facet, ()) or {}), "fields": fields}
    return kept


def with_columns(dataset: dict[str, Any], sources: Columns) -> dict[str, Any]:
    """A dataset's facets, with a schema facet from the source's columns if it had none."""
    facets = dict(dataset.get("facets") or {})
    if "schema" not in facets and dataset["name"] in sources:
        facets["schema"] = {"fields": sources[dataset["name"]]}
    return facets


def millis(when: str) -> str:
    """An ISO time to milliseconds, UTC: 2026-12-15T14:29:20.820373Z -> 2026-12-15T14:29:20.820Z.
    The server reads it into a Java date, which takes milliseconds."""
    parsed = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(UTC)
    return parsed.strftime("%Y-%m-%dT%H:%M:%S.") + f"{parsed.microsecond // 1000:03d}Z"


def source_columns(manifest: dict[str, Any], warehouse: Path) -> Columns:
    """Each dbt source's columns, by the name the events give it (database.schema.table). dbt's
    events carry no columns for sources, and OpenMetadata creates a table only from an event that
    lists them. They come from the source's declared columns in _sources.yml, or else from the
    warehouse, read the way dbt reads the source (the bronze lake table, whose columns are the
    bulk file's). A source with neither is left out."""
    import duckdb

    found: Columns = {}
    with duckdb.connect(str(warehouse), read_only=True) as con:
        con.execute("LOAD iceberg")
        for source in manifest["sources"].values():
            name = f"{source['database']}.{source['schema']}.{source['name']}"
            declared = source.get("columns") or {}
            if declared:
                found[name] = [
                    {"name": c["name"], "type": (c.get("data_type") or "unknown").upper()}
                    for c in declared.values()
                ]
                continue
            try:
                # nosec: relation_name is dbt's own rendering of the source, from its manifest
                rows = con.execute(f"DESCRIBE SELECT * FROM {source['relation_name']}").fetchall()
            except duckdb.Error:
                continue
            found[name] = [{"name": r[0], "type": r[1]} for r in rows]
    return found


def trim(event: dict[str, Any], sources: Columns | None = None) -> dict[str, Any]:
    """An OpenLineage event cut down to the fields OpenMetadata's event schema lists. Its server
    refuses an event with any field it doesn't know ("Invalid request format"), and dbt's events
    carry newer ones: the SQL dialect, a list of transformations on each column's sources, nested
    schema fields, data-quality assertions on inputs."""
    job = {"namespace": event["job"]["namespace"], "name": event["job"]["name"]}
    if sql := _pick((event["job"].get("facets") or {}).get("sql"), ("query",)):
        job["facets"] = {"sql": sql}
    return {
        "eventTime": millis(event["eventTime"]),
        "producer": event["producer"],
        "schemaURL": event["schemaURL"],
        "eventType": event["eventType"],
        "run": {"runId": event["run"]["runId"]},
        "job": job,
        "inputs": [
            {"namespace": d["namespace"], "name": d["name"],
             "facets": _dataset_facets(with_columns(d, sources or {}), output=False)}
            for d in event.get("inputs") or []
        ],
        "outputs": [
            {"namespace": d["namespace"], "name": d["name"],
             "facets": _dataset_facets(d.get("facets") or {}, output=True)}
            for d in event.get("outputs") or []
        ],
    }  # fmt: skip


class OpenMetadata:
    def __init__(self, url: str, token: str | None = None) -> None:
        self.url = url.rstrip("/")
        self.http = httpx.Client(base_url=f"{self.url}/api/v1", timeout=60)
        if token:
            self.http.headers["Authorization"] = f"Bearer {token}"

    def sign_in(self) -> str:
        email, password = ADMIN
        reply = self.http.post(
            "/users/login",
            json={"email": email, "password": base64.b64encode(password.encode()).decode()},
        )
        reply.raise_for_status()
        token = reply.json()["accessToken"]
        self.http.headers["Authorization"] = f"Bearer {token}"
        return token

    def wait(self, seconds: float = 300) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if self.http.get("/system/version").is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(3)
        raise RuntimeError("OpenMetadata did not start")

    def put(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        reply = self.http.put(path, json=body)
        reply.raise_for_status()
        return reply.json() if reply.content else {}

    def get(self, path: str, **params: Any) -> dict[str, Any]:
        reply = self.http.get(path, params=params)
        reply.raise_for_status()
        return reply.json()

    def patch(self, path: str, ops: list[dict[str, Any]]) -> None:
        reply = self.http.patch(
            path, content=json.dumps(ops), headers={"Content-Type": "application/json-patch+json"}
        )
        reply.raise_for_status()

    # 1. prepare

    def prepare(self) -> None:
        self.put("/teams", {"name": TEAM, "displayName": TEAM_NAME, "teamType": "Group"})
        self.put(
            "/services/databaseServices",
            {
                "name": SERVICE,
                "displayName": "Grumble warehouse (DuckDB)",
                "description": "The Grumble warehouse, built by dbt on DuckDB.",
                "serviceType": "CustomDatabase",
                "connection": {"config": {"type": "CustomDatabase"}},
            },
        )
        self.put(
            "/system/settings",
            {
                "config_type": "openLineageSettings",
                "config_value": {
                    "enabled": True,
                    "autoCreateEntities": True,
                    "namespaceToServiceMapping": {lineage.NAMESPACE: SERVICE},
                    "eventTypeFilter": ["COMPLETE"],
                },
            },
        )

    # 2. lineage

    def send(self, events: list[Any], sources: Columns) -> dict[str, Any]:
        """The COMPLETE events of dbt's models, one at a time, and what OpenMetadata made of each.

        The other COMPLETE events are dbt's test results: they name no output table, so the
        lineage endpoint has nothing to build from them and skips them. They aren't sent. Each
        event goes alone to the batch endpoint, whose reply says what became of it."""
        done = [
            trim(lineage.to_json(e), sources)
            for e in events
            if str(e.eventType).endswith("COMPLETE")
        ]
        models = [e for e in done if e["outputs"]]
        tables: dict[str, dict[str, Any]] = {}
        for event in models:
            reply = self.http.post("/openlineage/lineage/batch", json={"events": [event]})
            body = reply.json()
            summary = body.get("summary") or {}
            outcome = next(
                (k for k in ("successful", "partial", "failed", "skipped") if summary.get(k)),
                f"http {reply.status_code}",
            )
            table = event["outputs"][0]["name"]
            tables[table] = {"outcome": outcome, "edges": body.get("lineageEdgesCreated", 0)}
            reasons = [f["reason"] for f in body.get("failedEvents") or []]
            unresolved = [d["name"] for d in body.get("unresolvedDatasets") or []]
            if reasons or unresolved:
                tables[table] |= {"reasons": reasons, "unresolved": unresolved}
        outcomes = [t["outcome"] for t in tables.values()]
        return {
            "model_events": len(models),
            "test_events_not_sent": len(done) - len(models),
            "outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "edges": sum(t["edges"] for t in tables.values()),
            "tables": tables,
        }

    # 3. specs

    def table(self, fqn: str) -> dict[str, Any] | None:
        reply = self.http.get(f"/tables/name/{fqn}", params={"fields": "columns,owners"})
        return reply.json() if reply.is_success else None

    def apply_specs(self, manifest: dict[str, Any]) -> dict[str, int]:
        team = self.get(f"/teams/name/{TEAM}")
        counts = {"tables": 0, "described": 0, "owned": 0, "columns_described": 0}
        for node in manifest["nodes"].values():
            if node["resource_type"] not in ("model", "seed"):
                continue
            fqn = f"{SERVICE}.{node['database']}.{node['schema']}.{node['alias'] or node['name']}"
            found = self.table(fqn)
            if found is None:
                continue
            counts["tables"] += 1
            ops: list[dict[str, Any]] = []
            spec = lineage.spec(node)
            text = (node.get("description") or "") + spec_text(spec)
            if text and found.get("description") != text:  # the events set dbt's text alone
                ops.append({"op": "add", "path": "/description", "value": text})
                counts["described"] += 1
            owner = spec.get("owner")
            if owner == TEAM_NAME and not found.get("owners"):
                ops.append(
                    {"op": "add", "path": "/owners", "value": [{"id": team["id"], "type": "team"}]}
                )
                counts["owned"] += 1
            documented = {
                name.lower(): c.get("description")
                for name, c in node.get("columns", {}).items()
                if c.get("description")
            }
            for i, column in enumerate(found.get("columns", [])):
                text = documented.get(column["name"].lower())
                if text and not column.get("description"):
                    ops.append({"op": "add", "path": f"/columns/{i}/description", "value": text})
                    counts["columns_described"] += 1
            if ops:
                self.patch(f"/tables/{found['id']}", ops)
        return counts

    # 4. check

    def check(self, manifest: dict[str, Any]) -> dict[str, Any]:
        models = [
            n
            for n in manifest["nodes"].values()
            if n["resource_type"] == "model" and n["config"].get("materialized") != "ephemeral"
        ]
        found, owned, column_edges, with_columns = 0, 0, 0, []
        for node in models:
            fqn = f"{SERVICE}.{node['database']}.{node['schema']}.{node['alias'] or node['name']}"
            table = self.table(fqn)
            if table is None:
                continue
            found += 1
            owned += bool(table.get("owners"))
            graph = self.get(f"/lineage/table/name/{fqn}", upstreamDepth=1, downstreamDepth=0)
            edges = [
                e
                for e in graph.get("upstreamEdges", [])
                if (e.get("lineageDetails") or {}).get("columnsLineage")
            ]
            if edges:
                with_columns.append(fqn)
                column_edges += sum(len(e["lineageDetails"]["columnsLineage"]) for e in edges)
        return {
            "models": len(models),
            "tables_in_catalog": found,
            "tables_with_owner": owned,
            "tables_with_column_lineage": len(with_columns),
            "column_lineage_entries": column_edges,
            "with_column_lineage": sorted(with_columns),
        }


def build_fixture(root: Path) -> tuple[Path, Path]:
    """The two fixture copies built by dbt, with its docs' catalog.json (each column's type) next
    to the build's own artifacts. The docs go to a folder of their own first: `dbt docs generate`
    would otherwise overwrite the build's run_results.json, which the events are made from."""
    import shutil
    import subprocess

    from grumble.sample import EARLIER, ROOT, TODAY, dbt_build, land

    data, target = root / "data", root / "target"
    land(data, EARLIER, "2026-11-25")
    land(data, TODAY, "2026-12-09")
    dbt_build(data, target, root / "logs")
    dbt = Path(sys.executable).parent / "dbt"
    project = ROOT / "transform"
    subprocess.run(
        [str(dbt), "docs", "generate", "--project-dir", str(project), "--profiles-dir",
         str(project), "--target-path", str(root / "docs"), "--log-path", str(root / "logs")],
        env={**os.environ, "CFPB_DATA_DIR": str(data)}, check=True, capture_output=True,
    )  # fmt: skip
    shutil.copy(root / "docs" / "catalog.json", target / "catalog.json")
    return data, target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="grumble.openmetadata", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--url", default="http://localhost:8585")
    parser.add_argument("--project", type=Path, default=Path("transform"))
    parser.add_argument("--target", type=Path, help="the dbt build's target folder")
    parser.add_argument("--data", type=Path, help="the data folder dbt built")
    parser.add_argument("--fixture", type=Path, help="build the test fixture here and load that")
    parser.add_argument("--out", type=Path, help="write the check's counts here as JSON")
    args = parser.parse_args(argv)
    if args.fixture:
        args.data, args.target = build_fixture(args.fixture)
    if args.data is None or args.target is None:
        parser.error("give --target and --data, or --fixture")

    om = OpenMetadata(args.url)
    om.wait()
    om.sign_in()
    om.prepare()

    events = lineage.dbt_events(args.project, args.target, args.data)
    manifest = json.loads((args.target / "manifest.json").read_text())
    sources = source_columns(manifest, args.data / "warehouse.duckdb")
    sent = om.send(events, sources)

    result = {
        "events": lineage.summary(events),
        "sent": sent,
        "specs": om.apply_specs(manifest),
        "catalog": om.check(manifest),
    }
    print(json.dumps(result, indent=1))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1) + "\n")
    catalog = result["catalog"]
    # every model in the catalog with its owner, every model's lineage accepted, some column lineage
    ok = (
        catalog["tables_in_catalog"] == catalog["models"]
        and catalog["tables_with_owner"] == catalog["models"]
        and result["sent"]["outcomes"] == {"successful": catalog["models"]}
        and catalog["tables_with_column_lineage"] > 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
