import { useEffect, useState } from "react";
import { z } from "zod";

// The contract between the data pipeline and the site. `grumble publish` (Python) writes
// public/data/site.json; this schema checks it before anything renders, so a change on one side
// fails loudly instead of drawing a wrong chart.

const Step = z.object({
	name: z.string(),
	kind: z.string(),
	status: z.string(),
	seconds: z.number(),
});

/** A change against peer companies: 0.1 means 10% more complaints than peers would suggest. */
const Change = z.object({
	mean: z.number(),
	low: z.number(),
	high: z.number(),
	median: z.number(),
	rose: z.number(),
});

/** A forecast's errors over a backtest: per day, and as a share of the volume (overall and at 1, 7 and
 * 28 days ahead), with the share of actual days inside its range. */
const ForecastScores = z.object({
	mae: z.number(),
	wape: z.number(),
	coverage: z.number(),
	wape_day_1: z.number(),
	wape_day_7: z.number(),
	wape_day_28: z.number(),
});

export const SiteData = z.object({
	generated_at: z.string(),
	source: z.object({
		url: z.string().nullable(),
		last_modified: z.string().nullable(),
		snapshot_date: z.string().nullable(),
		bytes: z.number().nullable(),
	}),
	summary: z.object({
		complaints: z.number(),
		companies: z.number(),
		first_complaint: z.string(),
		last_complaint: z.string(),
		in_progress: z.number(),
		timely_share: z.number(),
		last_30_days: z.number(),
		credit_bureau_share: z.number(),
		snapshot_date: z.string(),
	}),
	latest_days: z.array(z.object({ day: z.string(), product_family: z.string(), complaints: z.number() })),
	monthly: z.array(
		z.object({
			month: z.string(),
			credit_bureaus: z.number(),
			other_companies: z.number(),
		}),
	),
	history: z.object({
		snapshots: z.array(
			z.object({
				snapshot_date: z.string(),
				complaints: z.number(),
				source: z.enum(["cfpb", "internet-archive"]),
			}),
		),
		changes: z.array(
			z.object({
				from_snapshot: z.string(),
				to_snapshot: z.string(),
				complaints: z.number(),
				added: z.number(),
				removed: z.number(),
				changed: z.number(),
				response_changed: z.number(),
				recategorized: z.number(),
				company_changed: z.number(),
				unchanged: z.number(),
			}),
		),
		transitions: z.array(
			z.object({
				from_snapshot: z.string(),
				to_snapshot: z.string(),
				from_response: z.string(),
				to_response: z.string(),
				complaints: z.number(),
			}),
		),
	}),
	/** Bronze as an Iceberg table: its commits, oldest first; null before the first. */
	lake: z
		.object({
			table: z.string(),
			format_version: z.number(),
			current_snapshot_id: z.string(),
			schemas: z.number(),
			columns: z.number(),
			partitioned_by: z.string(),
			commits: z.array(
				z.object({
					snapshot_id: z.string(),
					committed_at: z.string(),
					operation: z.string().nullable(),
					release: z.string().nullable(),
					added_rows: z.number(),
					total_rows: z.number(),
					schema_id: z.number().nullable(),
					/** How the copy is stored (#32), its file's size and the complaints it holds; null in
					 * data published before these were recorded. */
					stored_as: z.enum(["full", "changes"]).nullable().default(null),
					bytes: z.number().nullable().default(null),
					copy_rows: z.number().nullable().default(null),
				}),
			),
		})
		.nullable()
		.default(null),
	/** The daily API pull; null until the first one. */
	api: z
		.object({
			window_from: z.string(),
			window_to: z.string(),
			pulled_at: z.string(),
			complaints: z.number(),
			status: z.object({
				last_updated: z.string().nullable(),
				is_data_stale: z.boolean().nullable(),
				has_data_issue: z.boolean().nullable(),
			}),
			reconciliation: z.object({
				days: z.number(),
				days_from: z.string().nullable(),
				days_to: z.string().nullable(),
				in_both: z.number(),
				api_only: z.number(),
				bulk_only: z.number(),
				date_mismatch: z.number(),
				response_differs: z.number(),
			}),
			arrivals: z.array(z.object({ weekday: z.number(), hour: z.number(), per_day: z.number() })),
		})
		.nullable()
		.default(null),
	// Complaints before each enforcement action (#36); absent from site data published before it.
	before_enforcement: z
		.object({
			events: z.number(),
			actions: z.number(),
			matched_actions: z.number(),
			through: z.string(),
			left_out: z.object({ window: z.number(), small: z.number(), few_peers: z.number() }),
			method: z.object({
				baseline_months: z.array(z.number()),
				before_months: z.array(z.number()),
				after_months: z.array(z.number()),
				min_baseline_complaints: z.number(),
				peer_size_range: z.array(z.number()),
				resamples: z.number(),
			}),
			before: Change.nullable(),
			after: Change.nullable(),
			curve: z.array(z.object({ month: z.number(), change: z.number(), low: z.number(), high: z.number() })),
			by_event: z.array(
				z.object({
					company: z.string(),
					action: z.string(),
					url: z.string(),
					filed_on: z.string(),
					baseline_complaints: z.number(),
					peers: z.number(),
					before: z.number(),
					after: z.number(),
				}),
			),
		})
		.nullable()
		.default(null),
	// Fair comparisons (#55): states per 100,000 people, banks per $1 billion of deposits. Either part is
	// null until its source (Census, FDIC) has been fetched; absent from site data published before it.
	fair: z
		.object({
			states: z
				.object({
					year: z.number(),
					states: z.array(
						z.object({
							state: z.string(),
							name: z.string(),
							population: z.number(),
							complaints: z.number(),
							complaints_not_bureaus: z.number(),
							per_100k: z.number(),
							per_100k_not_bureaus: z.number(),
							/** The state's square on the tile map. */
							row: z.number(),
							col: z.number(),
						}),
					),
				})
				.nullable(),
			banks: z
				.object({
					deposits_as_of: z.string(),
					from: z.string(),
					to: z.string(),
					min_deposits_usd: z.number(),
					min_complaints: z.number(),
					unmatched: z.number(),
					banks: z.array(
						z.object({
							name: z.string(),
							holding_company: z.string(),
							deposits_usd: z.number(),
							complaints: z.number(),
							per_billion: z.number(),
							complaint_names: z.array(z.string()),
						}),
					),
				})
				.nullable(),
		})
		.nullable()
		.default(null),
	// Daily complaint volume forecast (#41), tested against the same weekday a week before. Null when
	// there is too little history (the sample); absent from site data published before it.
	forecast: z
		.object({
			complete_after_days: z.number(),
			complete_through: z.string(),
			train_from: z.string(),
			horizon_days: z.number(),
			level: z.number(),
			model: z.string(),
			baseline: z.string(),
			gap_days: z.number(),
			/** Average error as a share of the volume, per candidate, on the validation half-year. */
			validation: z.record(z.string(), z.number()),
			test: z.object({
				from: z.string(),
				to: z.string(),
				starts: z.number(),
				model: ForecastScores,
				baseline: ForecastScores,
			}),
			recent: z.array(z.object({ date: z.string(), complaints: z.number(), complete: z.boolean() })),
			forecast: z.array(
				z.object({ date: z.string(), complaints: z.number(), low: z.number(), high: z.number() }),
			),
		})
		.nullable()
		.default(null),
	pipeline: z.object({
		finished_at: z.string(),
		elapsed_seconds: z.number(),
		models: z.number(),
		tests: z.number(),
		tests_passed: z.number(),
		tests_warned: z.number().default(0),
		steps: z.array(Step),
	}),
});
export type SiteData = z.infer<typeof SiteData>;

type State =
	| { status: "loading" }
	| { status: "ready"; data: SiteData }
	| { status: "error"; message: string };

/** Load and validate /data/site.json in the browser. */
export function useSiteData(): State {
	const [state, setState] = useState<State>({ status: "loading" });
	useEffect(() => {
		let cancelled = false;
		fetch("/data/site.json")
			.then((r) => {
				if (!r.ok) throw new Error(`site data: HTTP ${r.status}`);
				return r.json();
			})
			.then((json) => {
				const parsed = SiteData.safeParse(json);
				if (cancelled) return;
				setState(
					parsed.success
						? { status: "ready", data: parsed.data }
						: { status: "error", message: "The published data doesn't match what this page expects." },
				);
			})
			.catch((e: unknown) => {
				if (!cancelled) setState({ status: "error", message: e instanceof Error ? e.message : String(e) });
			});
		return () => {
			cancelled = true;
		};
	}, []);
	return state;
}

/** Complaints are published after the company responds or 15 days pass, so recent days are incomplete.
 * Comparing older snapshots with today's data, a day's count is 98% to 100% final after 21 days (the
 * forecast's `complete_after_days`). */
export const ARRIVING_DAYS = 21;

export function daysBetween(a: string, b: string): number {
	return Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);
}
