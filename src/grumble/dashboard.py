"""The dashboard's data, from the semantic layer (#58).

The dashboard filters by year, product family, state and company, in any combination, and shows the
site's three metrics for whatever is selected. It works in the browser on one file: for each year,
product family, state and company, the counts behind the metrics (complaints, responses, on-time
responses, credit-bureau complaints), all from MetricFlow. The browser adds counts up and divides
at the end, so a rate is always the rate of the selection, never an average of rates.

To keep the file small, companies beyond the 50 with the most complaints (about 8% of complaints)
are grouped as one, and time is by year. Each column is stored once as a list, and text columns as
a list of codes into a list of their values.
"""

import json
from pathlib import Path
from typing import Any

from grumble.metrics import SemanticLayer

TOP_COMPANIES = 50
OTHER_COMPANIES = "All other companies"
UNKNOWN = "Not given"
COUNTS = ("complaints", "responses_count", "timely_responses_count", "credit_bureau_complaints")
DIMENSIONS = {
    "year": "metric_time__year",
    "product_family": "product__product_family",
    "state": "complaint__state",
    "company": "company__company_name",
}


def cube(layer: SemanticLayer) -> dict[str, Any]:
    """The counts by year, product family, state and company, in columns."""
    ranked = layer.rows(["complaints"], [DIMENSIONS["company"]], ["-complaints"])
    top = {r[DIMENSIONS["company"]] for r in ranked[:TOP_COMPANIES]}
    cells: dict[tuple[str, ...], list[int]] = {}
    for row in layer.rows(list(COUNTS), list(DIMENSIONS.values())):
        company = row[DIMENSIONS["company"]]
        key = (
            str(row[DIMENSIONS["year"]].year),
            row[DIMENSIONS["product_family"]] or UNKNOWN,
            row[DIMENSIONS["state"]] or UNKNOWN,
            company if company in top else OTHER_COMPANIES,
        )
        cell = cells.setdefault(key, [0] * len(COUNTS))
        for i, name in enumerate(COUNTS):
            cell[i] += row[name] or 0
    keys = sorted(cells)
    dimensions: dict[str, dict[str, list]] = {}
    for i, name in enumerate(DIMENSIONS):
        values = sorted({k[i] for k in keys})
        code = {v: c for c, v in enumerate(values)}
        dimensions[name] = {"values": values, "codes": [code[k[i]] for k in keys]}
    return {
        "dimensions": dimensions,
        "counts": {name: [cells[k][i] for k in keys] for i, name in enumerate(COUNTS)},
        "top_companies": TOP_COMPANIES,
    }


def publish(layer: SemanticLayer, out_dir: Path) -> Path:
    """Write dashboard/cube.json."""
    path = out_dir / "dashboard" / "cube.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cube(layer), separators=(",", ":")) + "\n")
    return path
