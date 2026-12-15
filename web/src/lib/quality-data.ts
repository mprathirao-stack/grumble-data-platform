import { z } from "zod";
import { useJson } from "./use-json";

// Every AI feature's test scores and failures (#127), written by the pipeline to /data/quality.json.
// This zod schema is the source of truth: `bun run contract` writes it to contracts/.

const Group = z.enum(["held-out", "development", "all"]);

const Score = z.object({
	group: Group,
	measure: z.string(),
	/** Null when the score is an average or an F1, not a count. */
	right: z.number().nullable(),
	total: z.number().nullable(),
	share: z.number(),
	/** The 95% interval, for counts only. */
	low: z.number().nullable(),
	high: z.number().nullable(),
});
export type Score = z.infer<typeof Score>;

const Feature = z.object({
	id: z.string(),
	name: z.string(),
	what: z.string(),
	model: z.string(),
	test_set: z.string(),
	caution: z.string(),
	doc: z.string(),
	/** Every scored run, newest first. */
	runs: z.array(z.object({ label: z.string(), scored_at: z.string().nullable(), scores: z.array(Score) })),
	/** A few of the last run's misses, held-out ones first; `failures_total` counts them all. */
	failures: z.array(z.object({ group: Group, input: z.string(), got: z.string(), expected: z.string() })),
	failures_total: z.number(),
});
export type Feature = z.infer<typeof Feature>;

export const Quality = z.object({
	features: z.array(Feature),
	/** AI features with no test of their own, and why. */
	not_scored: z.array(z.object({ name: z.string(), reason: z.string() })),
});
export type Quality = z.infer<typeof Quality>;

export const useQuality = () => useJson("/data/quality.json", Quality);

export const GROUP_LABELS = {
	"held-out": "Held-out test",
	development: "Used during development",
	all: "Whole test set",
} as const;

/** "7 of 9", or "83%" when the score isn't a count. */
export function scoreText(s: Pick<Score, "right" | "total" | "share">) {
	return s.right === null || s.total === null ? `${Math.round(s.share * 100)}%` : `${s.right} of ${s.total}`;
}

/** The feature's scores as rows (one per group and measure, held-out first) with a cell per run. */
export function scoreRows(feature: Pick<Feature, "runs">) {
	const rows = new Map<string, { group: Score["group"]; measure: string; cells: (Score | null)[] }>();
	feature.runs.forEach((run, i) => {
		for (const s of run.scores) {
			const key = `${s.group}|${s.measure}`;
			const row = rows.get(key) ?? {
				group: s.group,
				measure: s.measure,
				cells: feature.runs.map(() => null),
			};
			row.cells[i] = s;
			rows.set(key, row);
		}
	});
	return [...rows.values()].sort((a, b) => Number(b.group === "held-out") - Number(a.group === "held-out"));
}
