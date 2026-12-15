import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { Quality, type Score, scoreRows, scoreText } from "./quality-data";

const score = (over: Partial<Score>): Score => ({
	group: "development",
	measure: "Answered right",
	right: 7,
	total: 9,
	share: 7 / 9,
	low: 0.45,
	high: 0.94,
	...over,
});

test("a count is shown as a count, and an average as a percentage", () => {
	expect(scoreText(score({}))).toBe("7 of 9");
	expect(scoreText(score({ right: null, total: null, share: 0.833 }))).toBe("83%");
});

test("every run keeps its own cell, and held-out rows come first", () => {
	const rows = scoreRows({
		runs: [
			{ label: "Run 1", scored_at: null, scores: [score({ right: 37, total: 45 })] },
			{
				label: "Run 2",
				scored_at: null,
				scores: [score({ right: 42, total: 45 }), score({ group: "held-out", right: 5 })],
			},
		],
	});
	expect(rows.map((r) => r.group)).toEqual(["held-out", "development"]);
	expect(rows[0]?.cells.map((c) => c && scoreText(c))).toEqual([null, "5 of 9"]);
	expect(rows[1]?.cells.map((c) => c && scoreText(c))).toEqual(["37 of 45", "42 of 45"]);
});

test("the sample used by the browser tests passes the schema", () => {
	const sample = JSON.parse(
		readFileSync(new URL("../../e2e/fixtures/quality.json", import.meta.url), "utf8"),
	);
	expect(Quality.safeParse(sample).success).toBe(true);
});
