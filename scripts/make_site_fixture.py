"""Rebuild web/e2e/fixtures/site.json, the small sample the browser tests use.

Runs the real pipeline (bronze, dbt build, publish) on the two synthetic fixture snapshots and a
fake API pull in a temporary folder, the same way tests/test_end_to_end.py does. Run after
changing what is published:

    uv run python scripts/make_site_fixture.py
"""

import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from grumble import publish
from grumble.sample import EARLIER, ROOT, TODAY, dbt_build, fixture_api_hits, land, pull_api


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        data, target = work / "data", work / "target"
        land(data, TODAY, "2026-12-09")
        land(data, EARLIER, "2026-11-25")
        pull_api(data, fixture_api_hits(TODAY), datetime(2026, 12, 9, 20, tzinfo=UTC))
        dbt_build(data, target, work / "logs")
        publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", work / "site")
        out = ROOT / "web" / "e2e" / "fixtures" / "site.json"
        shutil.copy(work / "site" / "site.json", out)
        print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
