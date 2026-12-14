import { describe, expect, it } from "bun:test";
import { duration, type Run, runDisk, runSeconds } from "./status-data";

describe("duration", () => {
	it("shows seconds under a minute and minutes with padded seconds above", () => {
		expect(duration(38.4)).toBe("38 s");
		expect(duration(252)).toBe("4 min 12 s");
		expect(duration(605)).toBe("10 min 05 s");
	});
});

function run(steps: Run["steps"], data_bytes: number | null = null): Run {
	return {
		run_id: "r1",
		started_at: "2026-12-11T11:30:00+00:00",
		finished_at: "2026-12-11T11:40:00+00:00",
		status: "failed",
		failed_step: "build",
		steps,
		data_bytes,
	};
}

describe("runSeconds", () => {
	it("adds the step timings and counts steps that never ran as zero", () => {
		const r = run([
			{ step: "preflight", status: "ok", seconds: 2, error: null, read_bytes: null, written_bytes: null },
			{
				step: "build",
				status: "failed",
				seconds: 100.5,
				error: "dbt build failed",
				read_bytes: null,
				written_bytes: null,
			},
			{
				step: "publish",
				status: "not run",
				seconds: null,
				error: null,
				read_bytes: null,
				written_bytes: null,
			},
		]);
		expect(runSeconds(r)).toBe(102.5);
	});
});

describe("runDisk", () => {
	it("adds what the measured steps read and wrote", () => {
		const r = run([
			{ step: "api", status: "ok", seconds: 400, error: null, read_bytes: 1_000, written_bytes: 5_000 },
			{ step: "build", status: "ok", seconds: 60, error: null, read_bytes: 2_000, written_bytes: 7_000 },
			{
				step: "publish",
				status: "not run",
				seconds: null,
				error: null,
				read_bytes: null,
				written_bytes: null,
			},
		]);
		expect(runDisk(r)).toEqual({ read: 3_000, written: 12_000 });
	});

	it("is null for a run logged before disk use was recorded", () => {
		const r = run([
			{ step: "api", status: "ok", seconds: 400, error: null, read_bytes: null, written_bytes: null },
		]);
		expect(runDisk(r)).toBeNull();
	});
});
