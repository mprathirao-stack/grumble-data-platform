"""Rebuild web/e2e/fixtures/site.json, the small sample the browser tests use.

Runs the real pipeline (bronze, dbt build, publish) on the two synthetic fixture snapshots in a
temporary folder, the same way tests/test_end_to_end.py does. Run after changing what is published:

    uv run python scripts/make_site_fixture.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from test_end_to_end import EARLIER, FIXTURE, dbt_build, land  # noqa: E402

from grumble import publish  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        data, target = work / "data", work / "target"
        land(data, FIXTURE, "2026-12-09")
        land(data, EARLIER, "2026-11-25")
        dbt_build(data, target, work / "logs")
        publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", work / "site")
        out = ROOT / "web" / "e2e" / "fixtures" / "site.json"
        shutil.copy(work / "site" / "site.json", out)
        print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
