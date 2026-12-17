"""The whole pipeline on the synthetic fixture: bronze → dbt build (all tests) → publish → contract.

This runs in CI on every push, so a change to any layer is checked against every other layer,
including the site's data contract (contracts/site.schema.json, made from the site's zod schema).
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import jsonschema
import pytest

from grumble import journey, publish, report
from grumble.ingest import bronze
from grumble.sample import EARLIER, ROOT, dbt_build, fixture_api_hits, land, pull_api
from grumble.sample import TODAY as FIXTURE

SCHEMA = json.loads((ROOT / "contracts" / "site.schema.json").read_text())


@pytest.fixture
def built(tmp_path: Path) -> tuple[Path, Path]:
    """Today's snapshot, a full dbt build, then an older snapshot backfilled and built again.

    The second build is incremental, so this also checks that a backfilled *older* snapshot is
    picked up (the versions model adds snapshots it hasn't stored, not just newer ones).
    The first build runs before any API pull (the API models must build empty); the second
    after one, so the reconciliation's tests run on real rows.
    """
    data, target = tmp_path / "data", tmp_path / "dbt-target"
    land(data, FIXTURE, "2026-12-09")
    dbt_build(data, target, tmp_path / "logs")
    land(data, EARLIER, "2026-11-25")
    pull_api(data, fixture_api_hits(FIXTURE), datetime(2026, 12, 9, 20, tzinfo=UTC))
    dbt_build(data, target, tmp_path / "logs")
    return data, target


def test_dbt_build_passes_and_site_data_meets_the_contract(
    built: tuple[Path, Path], tmp_path: Path
):
    data, target = built
    out = tmp_path / "site"
    publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", out)
    site = json.loads((out / "site.json").read_text())

    jsonschema.validate(site, SCHEMA)
    assert site["summary"]["complaints"] == 4
    # the company pages: an index and one file per company, each meeting its contract
    contracts = ROOT / "contracts"
    company_files = sorted((out / "companies").glob("*.json"))
    index = json.loads((out / "companies" / "index.json").read_text())
    jsonschema.validate(index, json.loads((contracts / "company-index.schema.json").read_text()))
    company_schema = json.loads((contracts / "company.schema.json").read_text())
    for path in company_files:
        if path.name != "index.json":
            jsonschema.validate(json.loads(path.read_text()), company_schema)
    assert len(company_files) == len(index["companies"]) + 1
    # the table downloads: an index meeting its contract, and every file it lists
    tables = json.loads((out / "tables" / "index.json").read_text())
    jsonschema.validate(tables, json.loads((contracts / "table-index.schema.json").read_text()))
    assert {t["name"] for t in tables["not_published"]} == {
        "fct_complaints",
        "dim_complaint_history",
    }
    assert all((out / f["path"]).exists() for t in tables["tables"] for f in t["files"])
    assert any(t["name"] == "agg_company_month" and t["grain"] for t in tables["tables"])
    # every AI feature's scores, read from evals/
    quality = json.loads((out / "quality.json").read_text())
    jsonschema.validate(quality, json.loads((contracts / "quality.schema.json").read_text()))
    drafts = json.loads((out / "desk.json").read_text())
    jsonschema.validate(drafts, json.loads((contracts / "desk.schema.json").read_text()))
    # what people complain about: its one full year holds the sample's complaints
    listed = json.loads((out / "patterns.json").read_text())
    jsonschema.validate(listed, json.loads((contracts / "patterns.schema.json").read_text()))
    # real rows followed from the file to the tables: a current one's line is in the file as shown
    steps = json.loads((out / "journey.json").read_text())
    jsonschema.validate(steps, json.loads((contracts / "journey.schema.json").read_text()))
    assert steps["examples"] and steps["totals"]["complaints"] == site["summary"]["complaints"]
    current = [e for e in steps["examples"] if not e["removed"]]
    assert current and all(e["line"] in FIXTURE.read_text().splitlines() for e in current)
    # complaint 1005 is only in the older copy, which had more columns than today's file
    [gone] = [e for e in steps["examples"] if e["removed"]]
    assert (gone["complaint_id"], gone["cleaned"], gone["counted"]) == (1005, None, None)
    # the sample has no complaint with three answers and no enforcement actions
    assert steps["harder"] == {"history": None, "matching": None, "amounts": None}
    assert [s["name"] for s in steps["sources"]] == ["CFPB search service (API)"]
    # the sample is far too short for a forecast, which says so rather than guessing
    assert site["forecast"] is None
    # the dashboard: its counts meet the contract and add up to the site's summary
    cube = json.loads((out / "dashboard" / "cube.json").read_text())
    jsonschema.validate(cube, json.loads((contracts / "dashboard-cube.schema.json").read_text()))
    assert sum(cube["counts"]["complaints"]) == site["summary"]["complaints"]
    run = site["pipeline"]
    # one warning by design: complaint 1002's response differs between the API and the bulk file
    assert run["tests"] == run["tests_passed"] + run["tests_warned"]
    assert run["tests_passed"] > 0 and run["tests_warned"] == 1
    # bronze is an Iceberg table: today's release first, then the older one backfilled
    commits = site["lake"]["commits"]
    assert [(c["release"], c["added_rows"]) for c in commits] == [
        ("2026-12-09", 4),
        ("2026-11-25", 4),
    ]
    assert site["lake"]["schemas"] == 2  # the older file brought columns the table lacked
    feed = site["api"]
    assert (feed["window_from"], feed["window_to"], feed["complaints"]) == (
        "2026-11-15",
        "2026-12-09",
        4,
    )
    assert feed["reconciliation"] == {
        "days": 3, "days_from": "2026-11-15", "days_to": "2026-12-01", "in_both": 3, "api_only": 0,
        "bulk_only": 0, "date_mismatch": 0, "response_differs": 1,
    }  # fmt: skip
    assert sum(m["credit_bureaus"] + m["other_companies"] for m in site["monthly"]) == 4
    history = site["history"]
    assert [s["snapshot_date"] for s in history["snapshots"]] == ["2026-11-25", "2026-12-09"]
    assert history["changes"][0]["removed"] == 1
    assert history["transitions"][0]["to_response"] == "Closed with explanation"


def test_the_history_shown_on_the_site_follows_from_the_copies(
    built: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
):
    data, _ = built
    answered = """select complaint_id from gold.dim_complaint_history group by complaint_id
                  having count(distinct company_response) = 2 order by complaint_id limit 1"""
    monkeypatch.setattr(journey, "EXAMPLES", [("changed", "", "", answered)])
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        shown = journey.history(con, data)
    assert shown is not None
    # read from the stored copies and from the history table: the two must tell the same story
    for version in shown["versions"]:
        covered = [
            c["response"]
            for c in shown["in_copies"]
            if c["copy"] >= version["seen_from"]
            and (version["replaced_in"] is None or c["copy"] < version["replaced_in"])
        ]
        assert covered and set(covered) == {version["response"]}
    assert len(shown["versions"]) == 2


def test_history_records_every_kind_of_change(built: tuple[Path, Path]):
    data, _ = built
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        changes = con.sql(
            "select from_snapshot::varchar, to_snapshot::varchar, complaints, added, removed,"
            " changed, response_changed, recategorized, unchanged from gold.agg_snapshot_changes"
        ).fetchall()
        transitions = con.sql(
            "select from_response, to_response, complaints from gold.agg_response_transitions"
        ).fetchall()
        history = con.sql(
            "select complaint_id, version, valid_from::varchar, valid_to::varchar,"
            " company_response, is_removed from gold.dim_complaint_history"
            " order by complaint_id, version"
        ).fetchall()

    # 1001 is new, 1005 was removed, 1002 was closed, 1003 was recategorized, 1004 stayed the same.
    assert changes == [("2026-11-25", "2026-12-09", 4, 1, 1, 2, 1, 1, 1)]
    assert transitions == [("In progress", "Closed with explanation", 1)]
    assert history == [
        (1001, 1, "2026-12-09", None, "In progress", False),
        (1002, 1, "2026-11-25", "2026-12-09", "In progress", False),
        (1002, 2, "2026-12-09", None, "Closed with explanation", False),
        (1003, 1, "2026-11-25", "2026-12-09", "Closed with non-monetary relief", False),
        (1003, 2, "2026-12-09", None, "Closed with non-monetary relief", False),
        (1004, 1, "2026-11-25", None, "Closed with monetary relief", False),
        (1005, 1, "2026-11-25", None, "Closed with explanation", True),
    ]


def test_api_pull_reconciles_with_the_bulk_file(built: tuple[Path, Path]):
    data, _ = built
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        rows = con.sql(
            """select date_received::varchar, in_both, api_only, bulk_only, date_mismatch,
                      response_differs
               from gold.agg_api_reconciliation order by 1"""
        ).fetchall()
    # 1004 (Oct 2) is older than the API window and 1099 newer than the bulk file: both left out.
    # 1001 arrived 03:30 UTC on Dec 1 (Nov 30 in Eastern time) and still matches: UTC dates.
    assert rows == [
        ("2026-11-15", 1, 0, 0, 0, 0),
        ("2026-11-20", 1, 0, 0, 0, 1),
        ("2026-12-01", 1, 0, 0, 0, 0),
    ]


def test_the_findings_report_runs_on_the_sample(built: tuple[Path, Path], tmp_path: Path):
    data, _ = built
    page = report.export(tmp_path / "site", data_dir=data)
    html = page.read_text()
    # the site's own style came along (notebooks/findings.css), and every chart takes its colours
    # from it, so none stays a white box in dark mode
    assert "--f-bureaus" in html and "/fonts/instrument-sans.woff2" in html
    assert (ROOT / "web" / "public" / "fonts" / "instrument-sans.woff2").exists()
    assert "var(--f-others)" in html
    # with its code, for the "Show the code" button
    assert "agg_monthly_by_family" in html
    assert "What the complaints show" in html
    assert "The API pull checked against the bulk file" in html


def test_a_logged_run_writes_status_data_that_meets_the_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """The CLI logs each step under GRUMBLE_RUN_ID; `status` turns the log into status.json."""
    from grumble import cli, ops, paths

    data, site = tmp_path / "data", tmp_path / "site"
    monkeypatch.setattr(paths, "DATA_DIR", data)
    monkeypatch.setattr(paths, "WEB_DATA", site)
    monkeypatch.setenv("GRUMBLE_RUN_ID", "manual__2026-12-11T11:30:00+00:00")
    assert cli.main(["preflight", "--min-free-gb", "0"]) == 0
    with pytest.raises(RuntimeError):
        cli.main(["promote", str(tmp_path / "nothing-built")])  # fails, and is logged
    assert cli.main(["status", "--run-id", "manual__2026-12-11T11:30:00+00:00"]) == 1

    status = json.loads((site / "status.json").read_text())
    jsonschema.validate(status, json.loads((ROOT / "contracts" / "status.schema.json").read_text()))
    run = status["runs"][0]
    assert run["status"] == "failed"
    assert run["failed_step"] == "fetch"  # the first step that did not succeed: it never ran
    assert [s["status"] for s in run["steps"]][:1] == ["ok"]
    assert run["steps"][-1]["status"] == "failed"  # promote
    assert str(tmp_path) not in json.dumps(status)  # no local folder on the public page
    assert [s["step"] for s in run["steps"]] == ops.STEPS


def with_same_day_copy(tmp_path: Path, csv: Path, day: str) -> Path:
    """A data folder whose lake's newest copy is EARLIER (Nov 25), plus a same-day copy of csv."""
    import shutil

    data = tmp_path / "data"
    land(data, EARLIER, "2026-11-25")  # the lake's newest copy: two weeks old
    same_day = data / "check" / "complaints" / f"snapshot_date={day}" / "complaints.parquet"
    land(tmp_path / "today", csv, day)
    same_day.parent.mkdir(parents=True)
    shutil.copyfile(
        tmp_path / f"today/bronze/complaints/snapshot_date={day}/complaints.parquet", same_day
    )
    return data


def test_the_current_state_comes_from_the_same_day_copy_when_there_is_one(tmp_path: Path):
    """The lake's newest copy is two weeks old; the headline, the per-day chart and the API check
    use today's copy instead, while the history stays weekly (#85)."""
    data, target = with_same_day_copy(tmp_path, FIXTURE, "2026-12-09"), tmp_path / "dbt-target"
    pull_api(data, fixture_api_hits(FIXTURE), datetime(2026, 12, 9, 20, tzinfo=UTC))
    dbt_build(data, target, tmp_path / "logs", dbt_vars="{check_copy: true}")
    con = duckdb.connect(str(data / "warehouse.duckdb"), read_only=True)
    in_both, latest_day = con.sql(
        "select sum(in_both), max(date_received) from gold.agg_api_reconciliation"
    ).fetchall()[0]
    con.close()
    # compared with the 2026-12-09 copy: days up to Dec 8 are checked, not only those before Nov 25
    assert str(latest_day) > "2026-11-25"
    assert in_both > 0

    site = tmp_path / "site"
    publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", site)
    published = json.loads((site / "site.json").read_text())
    assert published["summary"]["snapshot_date"] == "2026-12-09"  # the headline: today's file
    assert published["summary"]["complaints"] == 4
    assert max(d["day"] for d in published["latest_days"]) == "2026-12-01"
    # the history only holds the lake's copies
    assert [s["snapshot_date"] for s in published["history"]["snapshots"]] == ["2026-11-25"]


def test_a_same_day_copy_with_far_fewer_complaints_stops_the_build(tmp_path: Path):
    import csv

    cut = tmp_path / "cut.csv"
    with FIXTURE.open(newline="") as src, cut.open("w", newline="") as out:
        csv.writer(out).writerows(list(csv.reader(src))[:3])  # the header and 2 of 4 complaints
    data = with_same_day_copy(tmp_path, cut, "2026-12-09")
    output = dbt_build(
        data, tmp_path / "dbt-target", tmp_path / "logs", dbt_vars="{check_copy: true}",
        expect_ok=False,
    )  # fmt: skip
    assert "FAIL 1 same_day_copy_not_shrunk" in output


def test_the_timely_answer_is_read_as_the_file_gives_it(built: tuple[Path, Path]):
    """Yes is on time and No is late, complaint by complaint."""
    import csv

    with FIXTURE.open(newline="") as src:
        want = {int(r["Complaint ID"]): r["Timely response?"] == "Yes" for r in csv.DictReader(src)}
    con = duckdb.connect(str(built[0] / "warehouse.duckdb"), read_only=True)
    got = dict(con.sql("select complaint_id, is_timely from silver.stg_complaints").fetchall())
    con.close()
    assert got == want
    assert set(want.values()) == {True, False}


def test_a_timely_answer_that_is_not_yes_or_no_stops_the_build(tmp_path: Path):
    """If the CFPB changed how it writes the answer, every complaint would look late."""
    import csv

    with FIXTURE.open(newline="") as src:
        rows = list(csv.DictReader(src))
    rows[0]["Timely response?"] = "Y"
    odd = tmp_path / "odd.csv"
    with odd.open("w", newline="") as out:
        writer = csv.DictWriter(out, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    data = tmp_path / "data"
    land(data, odd, "2026-12-09")
    output = dbt_build(data, tmp_path / "dbt-target", tmp_path / "logs", expect_ok=False)
    assert "FAIL 1 not_null_stg_complaints_is_timely" in output


def test_a_complaint_removed_between_pulls_is_not_counted_as_api_only(tmp_path: Path):
    """dlt merges pulls, so the API table keeps complaints an earlier pull saw. The CFPB removed
    1003 after the first pull: it is in neither today's file nor today's pull, so it is no
    difference; only what the newest pull returned is compared."""
    import csv

    with FIXTURE.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Complaint ID"] != "1003"]
    without = tmp_path / "without_1003.csv"
    with without.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    data, target = tmp_path / "data", tmp_path / "dbt-target"
    land(data, without, "2026-12-09")
    hits = fixture_api_hits(FIXTURE)
    pull_api(data, hits, datetime(2026, 12, 9, 20, tzinfo=UTC))
    removed = [h for h in hits if h["_source"]["complaint_id"] != "1003"]
    assert len(removed) == len(hits) - 1
    pull_api(data, removed, datetime(2026, 12, 9, 21, tzinfo=UTC))
    dbt_build(data, target, tmp_path / "logs")
    con = duckdb.connect(str(data / "warehouse.duckdb"), read_only=True)
    api_only, bulk_only = con.sql(
        "select sum(api_only), sum(bulk_only) from gold.agg_api_reconciliation"
    ).fetchall()[0]
    stale = con.sql("select count(*) from silver.stg_api_complaints where complaint_id = 1003")
    still_stored = stale.fetchall()[0][0]
    con.close()
    assert still_stored == 1  # the merged table still has it...
    assert (api_only, bulk_only) == (0, 0)  # ...but it is not reported as a difference


def test_a_smaller_copy_let_through_by_hand_shows_as_a_warning(tmp_path: Path):
    """Bronze refuses a far smaller copy (#48); one let through on purpose still shows up."""
    import csv

    cut = tmp_path / "cut.csv"
    with FIXTURE.open(newline="") as src, cut.open("w", newline="") as out:
        csv.writer(out).writerows(list(csv.reader(src))[:3])  # the header and 2 of 4 complaints

    data, target = tmp_path / "data", tmp_path / "dbt-target"
    land(data, EARLIER, "2026-11-25")
    with pytest.raises(bronze.ShrunkCopy):
        land(data, cut, "2026-12-09")
    land(data, cut, "2026-12-10", max_drop_share=0.6)
    output = dbt_build(data, target, tmp_path / "logs")
    assert "WARN 1 bulk_copy_not_shrunk" in output


# What a rerun is allowed to change: when things ran, not what the data says.
RUN_COLUMNS = {"pulled_at"}  # silver.stg_api_complaints: when the API was pulled
RUN_FIELDS = ["generated_at", "pipeline"]  # site.json: this build's time, steps and timings


def warehouse_rows(warehouse: Path) -> dict[str, list[tuple]]:
    """Every row of every silver, gold and reference table, in a stable order."""
    with duckdb.connect(str(warehouse), read_only=True) as con:
        tables = con.sql(
            "select table_schema || '.' || table_name from information_schema.tables"
            " where table_schema in ('silver', 'gold', 'reference') order by 1"
        ).fetchall()
        rows = {}
        for (table,) in tables:
            columns = [c[0] for c in con.sql(f"describe {table}").fetchall()]
            keep = ", ".join(f'"{c}"' for c in columns if c not in RUN_COLUMNS)
            rows[table] = con.sql(f"select {keep} from {table} order by all").fetchall()
    return rows


def site_files(site: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    for path in sorted(p for p in site.rglob("*") if p.is_file()):
        name = str(path.relative_to(site))
        if name == "site.json":
            data = json.loads(path.read_text())
            for field in RUN_FIELDS:
                data.pop(field)
            data["api"].pop("pulled_at")
            files[name] = data
        else:
            files[name] = path.read_bytes()
    return files


def test_running_the_same_day_twice_gives_the_same_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A rerun (a retried task, or a day run again by hand) changes no data (#50).

    The second pass runs every step again on the same inputs: bronze and the lake skip files they
    already hold, the API pull merges the same complaints on their ids, and the incremental history
    model adds nothing. Only the times of the run itself may differ.
    """
    from grumble import cli, lake, paths

    data, target = tmp_path / "data", tmp_path / "dbt-target"
    monkeypatch.setattr(paths, "DATA_DIR", data)
    monkeypatch.setattr(paths, "RAW_BULK", data / "raw" / "bulk")
    monkeypatch.setattr(paths, "BRONZE", data / "bronze")
    land(data, EARLIER, "2026-11-25")
    land(data, FIXTURE, "2026-12-09")
    hits, today = fixture_api_hits(FIXTURE), datetime(2026, 12, 9, 20, tzinfo=UTC)

    def run(site: Path) -> tuple[dict[str, list[tuple]], dict[str, object]]:
        assert cli.main(["bronze", "--all"]) == 0  # the real step: lands new copies, then the lake
        pull_api(data, hits, today)
        dbt_build(data, target, tmp_path / "logs")
        publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", site)
        return warehouse_rows(data / "warehouse.duckdb"), site_files(site)

    first_tables, first_site = run(tmp_path / "first")
    second_tables, second_site = run(tmp_path / "second")

    assert second_tables.keys() == first_tables.keys()
    for table in first_tables:
        assert second_tables[table] == first_tables[table], f"{table} changed on a rerun"
    assert second_site == first_site
    history = lake.history(data)
    assert history is not None and len(history["commits"]) == 2  # no new commit for the same files


def test_history_models_are_reused_until_a_copy_or_their_code_changes(tmp_path: Path):
    """#52: the two history models read every stored copy, so they are rebuilt only when a copy
    is added or their SQL changes; otherwise the build keeps them as they are."""
    data, target = tmp_path / "data", tmp_path / "dbt-target"
    compiled = target / "run" / "grumble" / "models" / "marts" / "dim_complaint_history.sql"

    def built_from_scratch() -> bool:
        return "lag(version_hash)" in compiled.read_text()

    land(data, EARLIER, "2026-11-25")
    land(data, FIXTURE, "2026-12-09")
    dbt_build(data, target, tmp_path / "logs")
    assert built_from_scratch()

    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        before = con.sql("select * from gold.dim_complaint_history order by all").fetchall()
    dbt_build(data, target, tmp_path / "logs")  # nothing new: reused
    assert not built_from_scratch()
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        assert con.sql("select * from gold.dim_complaint_history order by all").fetchall() == before

    # as if the table had been built by older code: the checksum differs, so it is rebuilt
    with duckdb.connect(str(data / "warehouse.duckdb")) as con:
        con.execute("update gold.dim_complaint_history set _model_checksum = 'older code'")
    dbt_build(data, target, tmp_path / "logs")
    assert built_from_scratch()
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        assert con.sql(
            "select count(*) from gold.dim_complaint_history where _model_checksum = 'older code'"
        ).fetchall() == [(0,)]


def test_the_semantic_layer_agrees_with_plain_sql(built: tuple[Path, Path]):
    """Every metric compiles from the semantic manifest, and the site's three agree with SQL written
    by hand on the sample (#57)."""
    from grumble import metrics

    data, target = built
    manifest = json.loads((target / "semantic_manifest.json").read_text())
    defined = {m["name"] for m in manifest["metrics"]}
    assert set(metrics.METRICS) <= defined
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        layer = metrics.SemanticLayer(target / "semantic_manifest.json", con)
        for name in sorted(defined):
            layer.rows([name])  # compiles and runs
        [got] = layer.rows(metrics.METRICS)
        [want] = con.sql(
            """
            select count(*), avg(f.is_timely::int), avg(c.is_credit_bureau::int)
            from gold.fct_complaints f join gold.dim_company c using (company_key)
            """
        ).fetchall()
        by_family = layer.rows(["complaints"], ["product__product_family"])
        [(families,)] = con.sql(
            "select count(distinct product_family) from gold.fct_complaints"
            " join gold.dim_product using (product_key)"
        ).fetchall()
    assert got["complaints"] == want[0] == 4
    assert got["timely_response_rate"] == pytest.approx(want[1])
    assert got["credit_bureau_share"] == pytest.approx(want[2])
    assert len(by_family) == families
    assert sum(r["complaints"] for r in by_family) == 4


def test_the_dashboard_groups_small_companies_and_keeps_every_count(
    built: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
):
    """With room for one named company, the rest fold into "All other companies" and no complaint,
    response or bureau complaint is lost (#58)."""
    from grumble import dashboard, metrics

    data, target = built
    monkeypatch.setattr(dashboard, "TOP_COMPANIES", 1)
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        cube = dashboard.cube(metrics.SemanticLayer(target / "semantic_manifest.json", con))
        [want] = con.sql(
            """
            select count(*), count(f.is_timely), count(*) filter (where f.is_timely),
                count(*) filter (where c.is_credit_bureau)
            from gold.fct_complaints f join gold.dim_company c using (company_key)
            """
        ).fetchall()
    companies = cube["dimensions"]["company"]["values"]
    assert len(companies) == 2
    assert dashboard.OTHER_COMPANIES in companies
    got = tuple(sum(cube["counts"][name]) for name in dashboard.COUNTS)
    assert got == want


def test_ask_runs_a_filled_in_form_through_the_semantic_layer(built: tuple[Path, Path]):
    """A form with a company, a state, dates and an order compiles with MetricFlow and runs on
    the sample; the company is found by part of its name (#64)."""
    from grumble import ask, metrics

    data, target = built
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        layer = metrics.SemanticLayer(target / "semantic_manifest.json", con)
        form = ask.Query(
            answerable=True,
            metrics=["complaints", "timely_response_rate"],
            group_by=["product_family"],
            filters=[ask.Filter(dimension="company", values=["Example Bank"])],
            start=datetime(2026, 9, 1).date(),
            end=datetime(2026, 12, 31).date(),
            order_by="complaints",
            limit=5,
        )
        answer = ask.run(
            layer, con, "Complaints about Example Bank by product since September?", form
        )
        by_state = ask.run(
            layer,
            con,
            "How many complaints came from TX?",
            ask.Query(
                answerable=True,
                metrics=["complaints"],
                filters=[ask.Filter(dimension="state", values=["TX"])],
            ),
        )
    assert answer.error == ""
    assert answer.companies == {"Example Bank": "EXAMPLE BANK N.A."}
    assert {r["product__product_family"]: r["complaints"] for r in answer.rows} == {
        "Mortgage": 1,
        "Bank accounts": 1,
    }
    assert "EXAMPLE BANK N.A." in answer.sql
    assert by_state.rows == [{"complaints": 1}]
