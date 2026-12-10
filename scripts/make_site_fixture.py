"""Rebuild web/e2e/fixtures/site.json, the small sample the browser tests use.

Runs the real pipeline (bronze, dbt build, publish) on the two synthetic fixture snapshots in a
temporary folder, the same way tests/test_end_to_end.py does. Run after changing what is published:

    uv run python scripts/make_site_fixture.py
"""

import shutil
import tempfile
from pathlib import Path

from grumble import publish
from grumble.sample import EARLIER, ROOT, TODAY, dbt_build, land


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        data, target = work / "data", work / "target"
        land(data, TODAY, "2026-12-09")
        land(data, EARLIER, "2026-11-25")
        dbt_build(data, target, work / "logs")
        publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", work / "site")
        out = ROOT / "web" / "e2e" / "fixtures" / "site.json"
        shutil.copy(work / "site" / "site.json", out)
        print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
