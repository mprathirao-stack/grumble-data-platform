"""Where each layer of the lake lives on disk. Override the root with CFPB_DATA_DIR."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Local work defaults to data-dev/; the scheduled run sets CFPB_DATA_DIR to production's own folder,
# so a dev build never touches the data the site is published from (`grumble dev-copy` fills dev).
DATA_DIR = Path(os.environ.get("CFPB_DATA_DIR", PROJECT_ROOT / "data-dev"))

RAW_BULK = DATA_DIR / "raw" / "bulk"  # the zip files exactly as downloaded
BRONZE = DATA_DIR / "bronze"  # raw rows as Parquet, all text, plus load metadata
WAREHOUSE = DATA_DIR / "warehouse.duckdb"  # dbt builds silver and gold here
ENFORCEMENT = BRONZE / "enforcement"  # CFPB enforcement action pages and parsed records
FDIC = BRONZE / "fdic"  # weekly copies of every active bank's deposits
CENSUS = BRONZE / "census"  # the Census Bureau's state population estimates, one file per vintage
CHECK = DATA_DIR / "check"  # a same-day copy of the bulk file, only for the API cross-check
DLT_STATE = DATA_DIR / "dlt"  # dlt's pipeline state (the API pull's high-water mark)
DBT_TARGET = PROJECT_ROOT / "transform" / "target"  # dbt's run_results.json lives here
MATCHES = PROJECT_ROOT / "transform" / "seeds" / "enforcement_company_matches.csv"  # reviewed
WEB_DATA = PROJECT_ROOT / "web" / "public" / "data"  # what the site downloads
LINKS = DATA_DIR / "links"  # company-name links (#42)
EVALS = PROJECT_ROOT / "evals"  # test sets and saved scores of the AI features
LINK_LABELS = PROJECT_ROOT / "evals" / "company-links" / "labels.csv"  # the checked pairs
SEGMENTS = DATA_DIR / "segments"  # companies grouped by complaint profile (#61)
THEMES = DATA_DIR / "themes"  # themes in the enforcement actions (#63)
SUMMARIES = DATA_DIR / "summaries"  # written company summaries (#78)
REVIEWS = DATA_DIR / "reviews"  # the weekly reviews (#128)
THEME_CHECKS = PROJECT_ROOT / "evals" / "themes" / "checked.csv"  # actions read and judged
MODELS = DATA_DIR / "models"  # model evaluations, and later the experiment log and registry
