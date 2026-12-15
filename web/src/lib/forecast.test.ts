import { expect, test } from "bun:test";
import { type Forecast, points } from "./forecast";

const scores = { mae: 1, wape: 0.05, coverage: 0.8, wape_day_1: 0.03, wape_day_7: 0.04, wape_day_28: 0.07 };
const f: Forecast = {
	complete_after_days: 21,
	complete_through: "2026-11-02",
	train_from: "2023-01-01",
	horizon_days: 2,
	level: 80,
	model: "MSTL",
	baseline: "SeasonalNaive",
	gap_days: 0,
	validation: { MSTL: 0.08, SeasonalNaive: 0.09 },
	test: { from: "2026-05-05", to: "2026-11-02", starts: 26, model: scores, baseline: scores },
	recent: [
		{ date: "2026-11-01", complaints: 100, complete: true },
		{ date: "2026-11-02", complaints: 110, complete: true },
		{ date: "2026-11-03", complaints: 40, complete: false },
	],
	forecast: [
		{ date: "2026-11-03", complaints: 120, low: 100, high: 140 },
		{ date: "2026-11-04", complaints: 125, low: 95, high: 150 },
	],
};

test("final days, still-filling days and the forecast line up by date", () => {
	expect(points(f)).toEqual([
		{ date: "2026-11-01", complete: 100 },
		// the dashed line starts on the last final day so the two lines join
		{ date: "2026-11-02", complete: 110, filling: 110 },
		{ date: "2026-11-03", filling: 40, forecast: 120, range: [100, 140] },
		{ date: "2026-11-04", forecast: 125, range: [95, 150] },
	]);
});
