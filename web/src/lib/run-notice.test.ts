import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runNotice } from "./run-notice";
import { type Run, StatusData } from "./status-data";

const file = JSON.parse(readFileSync(new URL("../../e2e/fixtures/status.json", import.meta.url), "utf8"));
const LAST_GOOD = "2026-12-14T11:40:00+00:00";
const hoursLater = (hours: number) => Date.parse(LAST_GOOD) + hours * 3_600_000;

function status(newest: Run["status"], lastGood: string | null = LAST_GOOD): StatusData {
	const data = StatusData.parse(file);
	data.objectives.freshness.last_success_at = lastGood;
	data.objectives.freshness.target_hours = 30;
	data.runs = data.runs.slice(0, 1).map((run) => ({ ...run, status: newest }));
	return data;
}

test("no notice after a good run, until it is older than the target", () => {
	expect(runNotice(status("succeeded"), hoursLater(1))).toBeNull();
	// a day later the next run is still going: not late yet
	expect(runNotice(status("succeeded"), hoursLater(24.5))).toBeNull();
	expect(runNotice(status("succeeded"), hoursLater(30))).toBeNull();
	expect(runNotice(status("succeeded"), hoursLater(30.1))).toEqual({ kind: "late", lastGood: LAST_GOOD });
});

test("a failed newest run is said at once, and stays a failed run when the data gets old", () => {
	expect(runNotice(status("failed"), hoursLater(24))).toEqual({ kind: "failed", lastGood: LAST_GOOD });
	expect(runNotice(status("failed"), hoursLater(90))?.kind).toBe("failed");
});

test("with no good run on record there is no date to give, so no notice", () => {
	expect(runNotice(status("failed", null), hoursLater(1))).toBeNull();
});
