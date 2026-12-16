import { z } from "zod";

// "Was this page useful?" (#132): what the form sends and how the server saves it.

/** Answers kept per day. Cloudflare's free plan has one daily allowance for the whole account, so
 * a flood of answers here must not use up the writes of anything else. */
export const PER_DAY = 200;
export const MAX_COMMENT = 500;
const MAX_BODY = 4000;

export const Answer = z.object({
	page: z
		.string()
		.max(120)
		.regex(/^\/[\w/-]*$/),
	useful: z.boolean(),
	comment: z.string().trim().max(MAX_COMMENT).default(""),
});
export type Answer = z.infer<typeof Answer>;

/** Blank out email addresses and numbers of 9 digits or more (phones, accounts; a date has 8): the form doesn't ask for them. */
export function withoutContacts(text: string) {
	return text
		.replace(/[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+/g, "[removed]")
		.replace(/\+?\d(?:[\s()./–-]*\d){8,}/g, "[removed]");
}

/** The part of Cloudflare's D1 this uses, so a test can run the same SQL on SQLite. */
export type Database = {
	prepare(sql: string): {
		bind(...values: (string | number | null)[]): { run(): Promise<{ meta: { changes: number } }> };
	};
};

/** Save one answer. False when the day's limit is reached: the check is part of the insert. */
export async function save(db: Database, answer: Answer, now: Date): Promise<boolean> {
	const day = now.toISOString().slice(0, 10);
	const comment = withoutContacts(answer.comment) || null;
	const { meta } = await db
		.prepare(
			`INSERT INTO feedback (day, page, useful, comment)
			 SELECT ?1, ?2, ?3, ?4 WHERE (SELECT count(*) FROM feedback WHERE day = ?1) < CAST(?5 AS INTEGER)`,
		)
		.bind(day, answer.page, answer.useful ? 1 : 0, comment, PER_DAY)
		.run();
	return meta.changes > 0;
}

const reply = (status: number, message: string) => Response.json({ message }, { status });

/** POST /feedback. Only this site's own pages may send to it. */
export async function receive(request: Request, db: Database | undefined, now = new Date()) {
	if (request.headers.get("origin") !== new URL(request.url).origin) return reply(403, "Not allowed.");
	const body = await request.text();
	if (body.length > MAX_BODY) return reply(413, "That is too long.");
	let sent: unknown;
	try {
		sent = JSON.parse(body);
	} catch {
		return reply(400, "That could not be read.");
	}
	const answer = Answer.safeParse(sent);
	if (!answer.success) return reply(400, "That could not be read.");
	try {
		if (!db) return reply(503, "Answers can't be saved right now.");
		return (await save(db, answer.data, now))
			? reply(201, "Saved.")
			: reply(429, "Today's limit for answers is reached. Please try again tomorrow.");
	} catch (error) {
		console.error("feedback not saved:", error instanceof Error ? error.message : "unknown");
		return reply(503, "Answers can't be saved right now.");
	}
}
