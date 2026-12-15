import { expect, test } from "bun:test";
import { breakdown, bureauShare, Cube, timelyRate, totals } from "./dashboard-data";

// Three rows: Ada Lending in IL (2024, 2025) and Rex Servicing in TX (2025).
const cube = Cube.parse({
	dimensions: {
		year: { values: ["2024", "2025"], codes: [0, 1, 1] },
		product_family: { values: ["Credit cards", "Mortgage"], codes: [0, 0, 1] },
		state: { values: ["IL", "TX"], codes: [0, 0, 1] },
		company: { values: ["Ada Lending", "Rex Servicing"], codes: [0, 0, 1] },
	},
	counts: {
		complaints: [10, 20, 30],
		responses_count: [10, 10, 30],
		timely_responses_count: [9, 10, 15],
		credit_bureau_complaints: [0, 0, 30],
	},
	top_companies: 50,
});

test("with no filters every row counts, and rates come from the summed counts", () => {
	const t = totals(cube, {});
	expect(t).toEqual({ complaints: 60, responses: 50, timely: 34, bureaus: 30 });
	expect(timelyRate(t)).toBe(34 / 50); // not the average of 0.9, 1.0 and 0.5
	expect(bureauShare(t)).toBe(0.5);
});

test("filters combine", () => {
	expect(totals(cube, { from: "2025" }).complaints).toBe(50);
	expect(totals(cube, { from: "2025", state: "IL" }).complaints).toBe(20);
	expect(totals(cube, { to: "2024", company: "Rex Servicing" }).complaints).toBe(0);
});

test("a value the data doesn't have selects nothing", () => {
	expect(totals(cube, { state: "ZZ" }).complaints).toBe(0);
	expect(breakdown(cube, { company: "Nobody" }, "year")).toEqual([]);
});

test("a breakdown ignores its own filter, keeps the others, and sorts biggest first", () => {
	const byState = breakdown(cube, { state: "IL", from: "2025" }, "state");
	expect(byState.map((r) => [r.value, r.totals.complaints])).toEqual([
		["TX", 30],
		["IL", 20],
	]);
	const byYear = breakdown(cube, { from: "2025" }, "year"); // years stay in order
	expect(byYear.map((r) => r.value)).toEqual(["2024", "2025"]);
});

test("no responses means no on-time rate rather than 0%", () => {
	expect(timelyRate({ complaints: 5, responses: 0, timely: 0, bureaus: 0 })).toBeNull();
	expect(bureauShare({ complaints: 0, responses: 0, timely: 0, bureaus: 0 })).toBeNull();
});

test("a malformed file is refused", () => {
	const broken = structuredClone(cube);
	broken.counts.complaints.pop();
	expect(Cube.safeParse(broken).success).toBe(false);
	const outOfRange = structuredClone(cube);
	outOfRange.dimensions.state.codes[0] = 9;
	expect(Cube.safeParse(outOfRange).success).toBe(false);
});
