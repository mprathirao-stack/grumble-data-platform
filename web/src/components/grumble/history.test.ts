import { describe, expect, it } from "bun:test";
import { nextCopyDue } from "./history";

describe("nextCopyDue", () => {
	it("is a week after the newest stored copy, across a month end", () => {
		const copies: Parameters<typeof nextCopyDue>[0] = [
			{ snapshot_date: "2026-10-21", complaints: 1, source: "internet-archive" },
			{ snapshot_date: "2026-12-28", complaints: 2, source: "cfpb" },
		];
		expect(nextCopyDue(copies)).toBe("2027-01-04");
	});

	it("is null before any copy is stored", () => {
		expect(nextCopyDue([])).toBeNull();
	});
});
