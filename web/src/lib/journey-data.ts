import { z } from "zod";
import { useJson } from "./use-json";

// How the CFPB's file becomes the site's tables, shown on real complaints. Written by the pipeline
// (src/grumble/journey.py) to /data/journey.json.

const count = z.number().int().nonnegative();
const Cell = z.object({ name: z.string(), value: z.string().nullable() });

export const JourneyExample = z.object({
	key: z.string(),
	title: z.string(),
	/** What this complaint shows. */
	why: z.string(),
	complaint_id: z.number().int(),
	/** The date of the newest saved copy that has it. */
	copy: z.string(),
	/** The complaint as one line of the CFPB's file. */
	line: z.string(),
	/** Its values in the order of `fields`; null is an empty cell. */
	raw: z.array(z.string().nullable()),
	/** The cleaned columns each field became; null when the newest file no longer has the complaint. */
	cleaned: z.array(z.array(z.object({ column: z.string(), value: z.string().nullable() }))).nullable(),
	/** The row of the monthly table that counts it. */
	counted: z
		.object({
			product_family: z.string(),
			taxonomy_era: z.string(),
			company_name: z.string(),
			is_credit_bureau: z.boolean(),
			month: z.string(),
			complaints: count,
			timely: count,
			closed_with_relief: count,
		})
		.nullable(),
	/** One entry per version, oldest first. */
	history: z.array(
		z.object({
			seen_from: z.string(),
			company_response: z.string().nullable(),
			is_timely: z.boolean().nullable(),
			product: z.string(),
		}),
	),
	last_seen: z.string(),
	removed: z.boolean(),
});
export type JourneyExample = z.infer<typeof JourneyExample>;

export const Journey = z.object({
	fields: z.array(z.object({ name: z.string(), columns: z.array(z.string()), rule: z.string() })),
	examples: z.array(JourneyExample),
	totals: z.object({
		complaints: count,
		short_zip: count,
		no_zip: count,
		tagged: count,
		no_sub_issue: count,
		copy: z.string().nullable(),
		copies: count,
		versions: count,
		companies: count,
		product_names: count,
		product_groups: count,
		monthly_rows: count,
	}),
	/** The three transformations that take the most work; null until their data is loaded. */
	harder: z.object({
		history: z
			.object({
				complaint_id: z.number().int(),
				/** What each saved copy said the company's answer was; null when it wasn't in the copy yet. */
				in_copies: z.array(z.object({ copy: z.string(), response: z.string().nullable() })),
				versions: z.array(
					z.object({
						seen_from: z.string(),
						replaced_in: z.string().nullable(),
						response: z.string().nullable(),
					}),
				),
				rows_compared: count,
				changed: count,
				removed: count,
				versions_total: count,
			})
			.nullable(),
		matching: z
			.object({
				pairs: z.array(
					z.object({
						outcome: z.enum(["same", "accepted", "rejected"]),
						action: z.string(),
						party: z.string(),
						company: z.string(),
						party_key: z.string(),
						company_key: z.string(),
						note: z.string().nullable(),
					}),
				),
				same: count,
				accepted: count,
				rejected: count,
				actions: count,
				linked: count,
			})
			.nullable(),
		amounts: z
			.object({
				action: z.string(),
				url: z.string().startsWith("https://www.consumerfinance.gov/"),
				sentence: z.string(),
				read: z.array(
					z.object({
						kind: z.enum(["civil_penalty", "redress", "disgorgement", "other"]),
						usd: count,
						/** Ordered but not expected to be paid, so left out of the totals. */
						suspended: z.boolean(),
					}),
				),
				found: count,
				actions: count,
				penalties: count,
				redress: count,
				suspended: count,
			})
			.nullable(),
	}),
	sources: z.array(
		z.object({
			name: z.string(),
			what: z.string(),
			use: z.string(),
			rows: count,
			before: z.array(Cell),
			after: z.array(Cell),
		}),
	),
});
export type Journey = z.infer<typeof Journey>;

/** Whether cleaning did more to a field than copy its text: split it, worked something out or changed the value. */
export function reshaped(raw: string | null, cleaned: { value: string | null }[]): boolean {
	return cleaned.length !== 1 || cleaned[0]?.value !== raw;
}

export const useJourney = () => useJson("/data/journey.json", Journey);
