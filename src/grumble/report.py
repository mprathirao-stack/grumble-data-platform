"""The findings report: notebooks/findings.py (marimo), exported to a static page for the site.

The notebook queries the warehouse; exporting runs it and keeps only its outputs (no code), so the
published page is plain HTML with every number computed at build time.
"""

import os
import subprocess
import sys
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[2] / "notebooks" / "findings.py"


def export(out_dir: Path, data_dir: Path | None = None) -> Path:
    """Run the notebook and write out_dir/findings/index.html. Raises if the export fails or if
    the page would reveal a local folder."""
    target = out_dir / "findings" / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    marimo = Path(sys.executable).parent / "marimo"
    env = dict(os.environ)
    if data_dir is not None:
        env["CFPB_DATA_DIR"] = str(data_dir)
    result = subprocess.run(
        [str(marimo), "export", "html", str(NOTEBOOK), "-o", str(target), "--no-include-code"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if result.returncode != 0 or not target.exists():
        raise RuntimeError(
            f"findings export failed:\n{result.stdout[-2000:]}{result.stderr[-2000:]}"
        )
    html = target.read_text()
    for folder in {str(NOTEBOOK.parents[1]), str(Path.home())}:
        if folder in html:
            target.unlink()
            raise RuntimeError("the findings page names a local folder; not publishing it")
    return target
