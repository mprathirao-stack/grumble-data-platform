import { describe, expect, test } from "bun:test";
import { fmt } from "./format";
import { daysBetween } from "./site-data";

describe("format", () => {
	test("dates are read as UTC days", () => {
		expect(fmt.date("2026-12-09")).toBe("Dec 9, 2026");
		expect(fmt.shortDay("2026-01-01")).toBe("Jan 1");
	});
	test("numbers", () => {
		expect(fmt.full(19739532)).toBe("19,739,532");
		expect(fmt.compact(19739532)).toBe("19.7M");
		expect(fmt.pct(0.9941)).toBe("99.4%");
	});
	test("days between two dates", () => {
		expect(daysBetween("2026-11-24", "2026-12-09")).toBe(15);
	});
});
