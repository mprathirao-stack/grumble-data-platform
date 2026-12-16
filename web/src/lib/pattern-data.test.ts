import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { covered, Patterns, recent } from "./pattern-data";

test("the latest three months are compared with the three before", () => {
	expect(recent([9, 9, 100, 100, 100, 50, 50, 50])).toBe(
		"150 in the latest 3 months, down from 300 in the 3 before",
	);
	expect(recent([100, 100, 100, 1000, 0, 0])).toContain("up from 300");
	expect(recent([100, 100, 100, 101, 101, 101])).toContain("about the same as the 3 before (300)");
});

test("too little history gives the count alone", () => {
	expect(recent([1, 2, 3])).toBe("6 in the latest 3 months");
	expect(recent([0, 0, 0, 1, 1, 1])).toBe("3 in the latest 3 months");
});

test("the browser tests' sample passes the schema, with a count for every month", () => {
	const file = new URL("../../e2e/fixtures/patterns.json", import.meta.url);
	const sample = Patterns.parse(JSON.parse(readFileSync(file, "utf8")));
	for (const p of [...sample.other.patterns, ...sample.credit_reporting.patterns]) {
		expect(p.by_month).toHaveLength(sample.months.length);
		expect(p.by_month.reduce((a, b) => a + b, 0)).toBe(p.complaints);
	}
	expect(covered(sample.other)).toBeCloseTo(0.6);
	expect(covered({ complaints: 0, patterns: [] })).toBe(0);
});
