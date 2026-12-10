import { describe, expect, it } from "bun:test";
import { duration, type Run, runSeconds } from "./status-data";

describe("duration", () => {
	it("shows seconds under a minute and minutes with padded seconds above", () => {
		expect(duration(38.4)).toBe("38 s");
		expect(duration(252)).toBe("4 min 12 s");
		expect(duration(605)).toBe("10 min 05 s");
	});
});

describe("runSeconds", () => {
	it("adds the step timings and counts steps that never ran as zero", () => {
		const run: Run = {
			run_id: "r1",
			started_at: "2026-12-11T11:30:00+00:00",
			finished_at: "2026-12-11T11:40:00+00:00",
			status: "failed",
			failed_step: "build",
			steps: [
				{ step: "preflight", status: "ok", seconds: 2, error: null },
				{ step: "build", status: "failed", seconds: 100.5, error: "dbt build failed" },
				{ step: "publish", status: "not run", seconds: null, error: null },
			],
		};
		expect(runSeconds(run)).toBe(102.5);
	});
});
