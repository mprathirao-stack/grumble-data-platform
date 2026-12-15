import { useEffect, useState } from "react";
import { z } from "zod";

// The daily run's status, written by `grumble status` to public/data/status.json at the end of every
// run (good or failed). Its JSON Schema is committed at contracts/status.schema.json and checked
// against the pipeline's output in CI, like site.json.

export const STEP_NAMES = [
	"preflight",
	"fetch",
	"bronze",
	"api",
	"check",
	"enforcement",
	"fdic",
	"census",
	"build",
	"publish",
	"report",
	"promote",
] as const;

const RunStep = z.object({
	step: z.enum(STEP_NAMES),
	status: z.enum(["ok", "failed", "not run"]),
	seconds: z.number().nonnegative().nullable(),
	error: z.string().nullable(),
	// bytes the step read from and wrote to disk (reads served from memory are not counted);
	// null for runs logged before these were recorded (missing in a status file written by an older
	// release counts as null, so a new site never fails on yesterday's data)
	read_bytes: z.number().int().nonnegative().nullable().default(null),
	written_bytes: z.number().int().nonnegative().nullable().default(null),
});

// A failed run's incident draft (grumble incident, #77): a local model's guess at the cause, each
// claim with the evidence lines it cites. Unconfirmed: nobody has checked it.
const Evidence = z.object({ id: z.string(), text: z.string() });
const Incident = z.object({
	cause: z.string(),
	cause_text: z.string().nullable(),
	cause_evidence: z.array(Evidence),
	claims: z.array(z.object({ text: z.string(), evidence: z.array(Evidence) })),
	checks: z.array(z.string()),
	dropped_claims: z.number().int().nonnegative(), // statements removed for citing nothing it saw
	tool_calls: z.array(z.string()), // the read-only tools it used, in order
	model: z.string(),
	drafted_at: z.string(),
	// what a person decided about it on the approval desk (#129), with their wording if they
	// changed it; null while it waits. A draft they sent back is not published.
	person: z
		.object({ decision: z.enum(["approved", "changed"]), text: z.string().nullable() })
		.nullable()
		.default(null),
});
export type Incident = z.infer<typeof Incident>;

const Run = z.object({
	run_id: z.string(),
	started_at: z.string(),
	finished_at: z.string(),
	status: z.enum(["succeeded", "failed"]),
	failed_step: z.enum(STEP_NAMES).nullable(),
	steps: z.array(RunStep),
	// the data folder's size after the run (raw files, lake, warehouse, logs); null before recorded
	data_bytes: z.number().int().nonnegative().nullable().default(null),
	// null after a good run, and for failed runs from before drafts or with no model answering
	incident: Incident.nullable().default(null),
});
export type Run = z.infer<typeof Run>;

export const StatusData = z.object({
	generated_at: z.string(),
	objectives: z.object({
		freshness: z.object({
			target_hours: z.number().positive(),
			last_success_at: z.string().nullable(),
			hours_since: z.number().nonnegative().nullable(),
			met: z.boolean(),
		}),
		success_rate: z.object({
			target: z.number().min(0).max(1),
			window_days: z.number().int().positive(),
			runs: z.number().int().nonnegative(),
			succeeded: z.number().int().nonnegative(),
			rate: z.number().min(0).max(1).nullable(),
			met: z.boolean(),
		}),
	}),
	// the CFPB's bulk file is missing and runs go on without it until grace_days have passed (D42);
	// null when it answers, and missing in files from before this was recorded
	bulk_outage: z
		.object({
			since: z.string(),
			last_checked: z.string(),
			error: z.string(),
			grace_days: z.number().int().positive(),
		})
		.nullable()
		.default(null),
	runs: z.array(Run),
});
export type StatusData = z.infer<typeof StatusData>;

type State =
	| { status: "loading" }
	| { status: "empty" }
	| { status: "ready"; data: StatusData }
	| { status: "error"; message: string };

/** Load and validate /data/status.json; a missing file means no run has been recorded yet. */
export function useStatusData(): State {
	const [state, setState] = useState<State>({ status: "loading" });
	useEffect(() => {
		let cancelled = false;
		async function load(): Promise<State> {
			const response = await fetch("/data/status.json");
			if (response.status === 404) return { status: "empty" };
			if (!response.ok) throw new Error(`status data: HTTP ${response.status}`);
			const parsed = StatusData.safeParse(await response.json());
			if (!parsed.success)
				return { status: "error", message: "The status file doesn't match what this page expects." };
			return parsed.data.runs.length ? { status: "ready", data: parsed.data } : { status: "empty" };
		}
		load()
			.then((next) => {
				if (!cancelled) setState(next);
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

/** "4 min 12 s" / "38 s" from seconds. */
export function duration(seconds: number) {
	const s = Math.round(seconds);
	return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

/** Bytes a run read from and wrote to disk, over its steps; null when it recorded none. */
export function runDisk(run: Run): { read: number; written: number } | null {
	const measured = run.steps.filter((s) => s.read_bytes !== null && s.written_bytes !== null);
	if (measured.length === 0) return null;
	return {
		read: measured.reduce((t, s) => t + (s.read_bytes ?? 0), 0),
		written: measured.reduce((t, s) => t + (s.written_bytes ?? 0), 0),
	};
}

/** How long a run took, from its step timings (steps that never ran count as zero). */
export function runSeconds(run: Run) {
	return run.steps.reduce((total, s) => total + (s.seconds ?? 0), 0);
}
