import { z } from "zod";
import { useJson } from "./use-json";

// The weekly reviews (#128), written by the pipeline to /data/reviews.json, newest first. This zod
// schema is the source of truth: `bun run contract` writes it to contracts/.

const Sentence = z.object({
	text: z.string(),
	/** The ids of the facts the sentence uses. */
	facts: z.array(z.string()),
});

const Review = z.object({
	week_start: z.string(),
	week_end: z.string(),
	written_at: z.string(),
	model: z.string(),
	/** Worked out by code, so it is shown even when the text was held back. */
	scorecard: z.array(z.object({ label: z.string(), value: z.string(), ok: z.boolean().nullable() })),
	facts: z.array(z.object({ id: z.string(), text: z.string(), url: z.string() })),
	/** The id of the fact the review is about. */
	main: z.string(),
	/** Null when the draft failed its checks and was held back. */
	text: z.object({ headline: Sentence, points: z.array(Sentence), watch: z.array(Sentence) }).nullable(),
	corrections: z.array(z.object({ date: z.string(), text: z.string() })),
});
export type Review = z.infer<typeof Review>;

export const Reviews = z.object({ reviews: z.array(Review) });
export type Reviews = z.infer<typeof Reviews>;

export const useReviews = () => useJson("/data/reviews.json", Reviews);

const day = (iso: string, year = false) =>
	new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", {
		month: "long",
		day: "numeric",
		year: year ? "numeric" : undefined,
		timeZone: "UTC",
	});

/** "December 7 to December 13, 2026". */
export const weekLabel = (r: Pick<Review, "week_start" | "week_end">) =>
	`${day(r.week_start)} to ${day(r.week_end, true)}`;

/** The facts as a numbered list, so a sentence can point to them as 1, 2, ... */
export function citations(review: Pick<Review, "facts">, ids: string[]) {
	return [...new Set(ids)]
		.map((id) => review.facts.findIndex((f) => f.id === id) + 1)
		.filter((n) => n > 0)
		.sort((a, b) => a - b);
}
