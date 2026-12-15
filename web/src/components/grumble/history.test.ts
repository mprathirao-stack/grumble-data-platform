import { describe, expect, test } from "bun:test";
import { shownCopies } from "./history";

describe("shownCopies", () => {
	const copy = (day: number): Parameters<typeof shownCopies>[0][number] => ({
		snapshot_date: `2026-12-${String(day).padStart(2, "0")}`,
		complaints: 100 + day,
		source: "cfpb",
	});

	test("shows every copy while there are few", () => {
		const copies = [copy(1), copy(2)];
		expect(shownCopies(copies)).toEqual(copies);
	});

	test("shows the eight newest, oldest first, once copies are daily", () => {
		const copies = Array.from({ length: 20 }, (_, i) => copy(i + 1));
		expect(shownCopies(copies).map((c) => c.snapshot_date)).toEqual(
			copies.slice(12).map((c) => c.snapshot_date),
		);
	});
});
