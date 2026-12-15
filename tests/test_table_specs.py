"""Every table the site or the findings report reads has a complete spec (docs/table-specs.md)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
READERS = [
    ROOT / "src" / "grumble" / name
    for name in (
        "publish.py",
        "companies.py",
        "before_enforcement.py",
        "fair.py",
        "early_warning.py",
    )
] + [ROOT / "notebooks" / "findings.py"]
MODEL_FILES = sorted((ROOT / "transform" / "models").glob("*/_*.yml"))
FIELDS = ("grain", "owner", "freshness", "used_by", "breaking_changes")


def tables_read() -> set[str]:
    """Model names the readers query as silver.<name> or gold.<name>."""
    found: set[str] = set()
    for path in READERS:
        # a name followed by "(" is a table macro such as complaints_as_of(day), not a table
        found |= set(re.findall(r"\b(?:silver|gold)\.([a-z_]+)\b(?!\s*\()", path.read_text()))
    return found


def specs() -> dict[str, dict]:
    """Each model's meta.spec block, by model name (an empty dict when it has none)."""
    out: dict[str, dict] = {}
    for path in MODEL_FILES:
        for model in yaml.safe_load(path.read_text()).get("models", []):
            out[model["name"]] = model.get("config", {}).get("meta", {}).get("spec", {})
    return out


def test_the_readers_name_published_tables() -> None:
    # guards the regex: if the readers stop matching, the spec check below would pass vacuously
    assert {"fct_complaints", "agg_api_reconciliation", "stg_copies"} <= tables_read()


def test_every_table_read_by_the_site_or_report_has_a_complete_spec() -> None:
    all_specs = specs()
    missing = sorted(t for t in tables_read() if t not in all_specs)
    assert not missing, f"read but not a dbt model: {missing}"
    incomplete = {
        table: [f for f in FIELDS if not all_specs[table].get(f)]
        for table in sorted(tables_read())
        if any(not all_specs[table].get(f) for f in FIELDS)
    }
    assert not incomplete, f"tables without a complete spec (see docs/table-specs.md): {incomplete}"


def test_every_model_has_a_complete_spec_and_an_owner() -> None:
    # the catalog (docs/lineage.md) shows each table's owner, so none may be left without one
    models = {path.stem for path in (ROOT / "transform" / "models").glob("*/*.sql")}
    all_specs = specs()
    assert models <= set(all_specs), f"models not in a yml file: {sorted(models - set(all_specs))}"
    incomplete = {m: [f for f in FIELDS if not all_specs[m].get(f)] for m in sorted(models)}
    assert not {m: f for m, f in incomplete.items() if f}, incomplete


def test_the_breaking_change_rules_exist() -> None:
    for table in tables_read():
        assert (ROOT / specs()[table]["breaking_changes"]).is_file()
