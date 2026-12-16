import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { citations, Reviews, weekLabel } from "./review-data";

test("a week is named by its first and last day", () => {
	expect(weekLabel({ week_start: "2026-12-28", week_end: "2027-01-03" })).toBe(
		"December 28 to January 3, 2027",
	);
});

test("a sentence points to its facts by number, in order and once each", () => {
	const facts = ["runs", "volume", "actions"].map((id) => ({ id, text: "", url: "/" }));
	expect(citations({ facts }, ["actions", "runs", "actions", "unknown"])).toEqual([1, 3]);
});

test("the sample used by the browser tests passes the schema", () => {
	const sample = JSON.parse(
		readFileSync(new URL("../../e2e/fixtures/reviews.json", import.meta.url), "utf8"),
	);
	expect(Reviews.safeParse(sample).success).toBe(true);
});
