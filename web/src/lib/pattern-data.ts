import { z } from "zod";
import { fmt } from "./format";
import { useJson } from "./use-json";

// The most common kinds of complaint (#158), written by the pipeline to /data/patterns.json.

const count = z.number().int().nonnegative();

export const Pattern = z.object({
	key: z.string(),
	/** The kind of complaint in plain English, or the CFPB's label where nobody has written one yet. */
	name: z.string(),
	family: z.string(),
	issue: z.string(),
	sub_issue: z.string().nullable(),
	complaints: count,
	/** Share of the complaints companies have closed that ended in relief; null when none are closed. */
	relief_share: z.number().min(0).max(1).nullable(),
	/** One count for each of the page's months. */
	by_month: z.array(count),
	/** A made-up example a person approved; null until then. */
	example: z.object({ text: z.string(), model: z.string(), changed: z.boolean() }).nullable(),
	/** A CFPB enforcement action about the same problem, where one fits. */
	case: z
		.object({
			title: z.string(),
			filed_on: z.string().nullable(),
			url: z.string().startsWith("https://www.consumerfinance.gov/"),
			closed: z.boolean(),
			text: z.string(),
		})
		.nullable(),
});
export type Pattern = z.infer<typeof Pattern>;

const Part = z.object({ complaints: count, patterns: z.array(Pattern) });

export const Patterns = z.object({
	/** The first day of each month counted, oldest first. */
	months: z.array(z.string()).min(1),
	other: Part,
	credit_reporting: Part,
});
export type Patterns = z.infer<typeof Patterns>;

/** The share of a part's complaints that its listed patterns cover. */
export function covered(part: Patterns["other"]): number {
	const listed = part.patterns.reduce((sum, p) => sum + p.complaints, 0);
	return part.complaints ? listed / part.complaints : 0;
}

/** The latest three months against the three before, in words. Changes under 5% are "about the same". */
export function recent(byMonth: number[]): string {
	const sum = (months: number[]) => months.reduce((a, b) => a + b, 0);
	const now = sum(byMonth.slice(-3));
	const before = sum(byMonth.slice(-6, -3));
	const counts = `${fmt.full(now)} in the latest 3 months`;
	if (byMonth.length < 6 || before === 0) return counts;
	const change = now / before - 1;
	if (Math.abs(change) < 0.05) return `${counts}, about the same as the 3 before (${fmt.full(before)})`;
	return `${counts}, ${change > 0 ? "up" : "down"} from ${fmt.full(before)} in the 3 before`;
}

export const usePatterns = () => useJson("/data/patterns.json", Patterns);
