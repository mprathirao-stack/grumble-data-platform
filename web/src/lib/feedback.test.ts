import { Database as Sqlite } from "bun:sqlite";
import { beforeEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { type Database, PER_DAY, receive, withoutContacts } from "./feedback";

// The real migration and SQL, on SQLite, which is what D1 runs.
const migration = readFileSync(new URL("../../migrations/0001_feedback.sql", import.meta.url), "utf8");
const NOW = new Date("2026-12-15T23:59:00Z");
let sqlite: Sqlite;
let db: Database;

beforeEach(() => {
	sqlite = new Sqlite(":memory:");
	sqlite.run(migration);
	db = {
		prepare: (sql) => ({
			bind: (...values) => ({
				run: async () => ({ meta: { changes: sqlite.prepare(sql).run(...values).changes } }),
			}),
		}),
	};
});

const send = (body: unknown, origin = "https://site.test", to: Database | undefined = db) =>
	receive(
		new Request("https://site.test/feedback", {
			method: "POST",
			headers: { origin },
			body: typeof body === "string" ? body : JSON.stringify(body),
		}),
		to,
		NOW,
	);
const rows = () => sqlite.query("SELECT day, page, useful, comment FROM feedback").all();

test("an answer is saved with its day and nothing about the reader", async () => {
	expect((await send({ page: "/status", useful: false, comment: " Where is the date? " })).status).toBe(201);
	expect(rows()).toEqual([{ day: "2026-12-15", page: "/status", useful: 0, comment: "Where is the date?" }]);
});

test("a comment is optional", async () => {
	expect((await send({ page: "/", useful: true })).status).toBe(201);
	expect(rows()).toEqual([{ day: "2026-12-15", page: "/", useful: 1, comment: null }]);
});

test("email addresses and long numbers are blanked, ordinary numbers stay", () => {
	expect(withoutContacts("Write to ada@example.com or +1 (555) 010-9999.")).toBe(
		"Write to [removed] or [removed].",
	);
	expect(withoutContacts("From 2026-12-15, or 2023 2024")).toBe("From 2026-12-15, or 2023 2024");
	expect(withoutContacts("555/010/9999")).toBe("[removed]");
	expect(withoutContacts("The 2026 chart shows 182,408 complaints")).toBe(
		"The 2026 chart shows 182,408 complaints",
	);
});

test("what isn't an answer from this site is refused and nothing is saved", async () => {
	const good = { page: "/", useful: true };
	expect((await send(good, "https://other.test")).status).toBe(403);
	expect((await send("{")).status).toBe(400);
	expect((await send({ ...good, page: "https://other.test" })).status).toBe(400);
	expect((await send({ ...good, useful: "yes" })).status).toBe(400);
	expect((await send({ ...good, comment: "x".repeat(501) })).status).toBe(400);
	expect((await send("x".repeat(5000))).status).toBe(413);
	expect(rows()).toEqual([]);
});

test("the daily limit holds", async () => {
	for (let n = 0; n < PER_DAY; n++) await send({ page: "/", useful: true });
	expect((await send({ page: "/", useful: true })).status).toBe(429);
	expect(rows()).toHaveLength(PER_DAY);
});

test("without a database, or before its table exists, the reader is told", async () => {
	expect(
		(
			await receive(
				new Request("https://site.test/feedback", {
					method: "POST",
					headers: { origin: "https://site.test" },
					body: '{"page":"/","useful":true}',
				}),
				undefined,
			)
		).status,
	).toBe(503);
	sqlite.run("DROP TABLE feedback");
	expect((await send({ page: "/", useful: true })).status).toBe(503);
});
