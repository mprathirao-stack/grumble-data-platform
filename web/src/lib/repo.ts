// Links to the project's public repository, in one place.
export const REPO = "https://github.com/mprathirao-stack/grumble-data-platform";

/** The code or document behind each part of the site (paths in the repository; repo.test.ts checks them). */
export const CODE = {
	about: "docs/guide.md",
	latest: "transform/models/marts/fct_complaints.sql",
	forecast: "src/grumble/forecast.py",
	trends: "transform/models/marts/agg_monthly_by_family.sql",
	compare: "src/grumble/fair.py",
	enforcement: "src/grumble/before_enforcement.py",
	changes: "transform/models/marts/dim_complaint_history.sql",
	feed: "transform/models/marts/agg_api_reconciliation.sql",
	pipeline: "orchestration/dags/grumble_daily.py",
	dashboard: "transform/models/semantic/_semantic.yml",
	complaints: "src/grumble/patterns.py",
	companies: "src/grumble/match.py",
	findings: "notebooks/findings.py",
	journey: "src/grumble/journey.py",
	amounts: "src/grumble/ingest/enforcement.py",
	cleaning: "transform/models/staging/stg_complaints.sql",
	tables: "src/grumble/tables.py",
	sql: "web/src/lib/sql-engine.ts",
	reviews: "src/grumble/review.py",
	quality: "src/grumble/quality.py",
	desk: "src/grumble/desk.py",
	status: "src/grumble/ops.py",
	decisions: "docs/decisions.md",
	tests: "tests",
} as const;

export const onGitHub = (part: keyof typeof CODE) =>
	`${REPO}/${part === "tests" ? "tree" : "blob"}/main/${CODE[part]}`;
