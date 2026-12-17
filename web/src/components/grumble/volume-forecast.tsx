import {
	Area,
	CartesianGrid,
	ComposedChart,
	Line,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { type Forecast, type Point, points } from "#/lib/forecast";
import { fmt } from "#/lib/format";

type Scores = Forecast["test"]["model"];

/** Plain names for the statsforecast models. */
const MODEL_NAMES: Record<string, string> = {
	SeasonalNaive: "Same weekday last week",
	AutoETS: "Exponential smoothing (AutoETS)",
	MSTL: "Weekly and yearly patterns (MSTL)",
};
const modelName = (m: string) => MODEL_NAMES[m] ?? m;

/** Errors within 3% of each other (relative) are reported as a tie. */
const TIE = 0.03;

export function VolumeForecast({ forecast: f }: { forecast: Forecast }) {
	const data = points(f);
	const { model, baseline } = f.test;
	const comparison = (m: number, b: number) =>
		Math.abs(m - b) < TIE * b ? "about as good as" : m < b ? "better than" : "worse than";
	const near = comparison(model.wape_day_1, baseline.wape_day_1);
	const far = comparison(model.wape_day_28, baseline.wape_day_28);
	const ahead =
		near === far
			? `That holds both one day and four weeks ahead: ${near} repeating last week.`
			: `One day ahead it was ${near} repeating last week, and four weeks ahead ${far} it.`;
	return (
		<div className="space-y-6">
			<ChartCard
				title="Complaints per day: recent counts and the forecast"
				subtitle={`Solid: days whose count is final (${f.complete_after_days} days after filing). Dashed: days still filling. The forecast starts the day after ${fmt.date(f.complete_through)}, with a range that held ${f.level}% of actual days in testing.`}
				table={
					<NumbersTable
						head={["Day", "Counted so far", "Final?", "Forecast", `Range (${f.level}%)`]}
						rows={data.map((p) => {
							const actual = p.complete ?? (p.date === f.complete_through ? undefined : p.filling);
							return [
								p.date,
								actual === undefined ? "" : fmt.full(actual),
								actual === undefined ? "" : p.complete !== undefined ? "yes" : "still filling",
								p.forecast === undefined ? "" : fmt.full(p.forecast),
								p.range ? `${fmt.full(p.range[0])} to ${fmt.full(p.range[1])}` : "",
							];
						})}
					/>
				}
			>
				<div className="h-72">
					<ResponsiveContainer width="100%" height="100%">
						<ComposedChart data={data} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
							<CartesianGrid vertical={false} stroke="var(--border)" />
							<XAxis
								dataKey="date"
								tickFormatter={fmt.shortDay}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={{ stroke: "var(--border)" }}
								minTickGap={32}
							/>
							<YAxis
								tickFormatter={fmt.compact}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={false}
								width={44}
							/>
							<Tooltip
								content={({ active, payload }) => {
									const p = payload?.[0]?.payload as Point | undefined;
									if (!active || !p) return null;
									const rows: { name: string; value: string; color?: string }[] = [];
									if (p.complete !== undefined)
										rows.push({
											name: "Complaints (final)",
											value: fmt.full(p.complete),
											color: "var(--chart-1)",
										});
									else if (p.filling !== undefined)
										rows.push({
											name: "Counted so far",
											value: fmt.full(p.filling),
											color: "var(--chart-1)",
										});
									if (p.forecast !== undefined)
										rows.push({ name: "Forecast", value: fmt.full(p.forecast), color: "var(--brand)" });
									if (p.range)
										rows.push({
											name: `Range (${f.level}%)`,
											value: `${fmt.full(p.range[0])} to ${fmt.full(p.range[1])}`,
										});
									return <Tip label={fmt.date(p.date)} rows={rows} />;
								}}
							/>
							<Area
								dataKey="range"
								stroke="none"
								fill="var(--brand)"
								fillOpacity={0.15}
								isAnimationActive={false}
								connectNulls={false}
							/>
							<Line
								dataKey="complete"
								stroke="var(--chart-1)"
								strokeWidth={2}
								dot={false}
								isAnimationActive={false}
							/>
							<Line
								dataKey="filling"
								stroke="var(--chart-1)"
								strokeWidth={2}
								strokeDasharray="4 4"
								dot={false}
								isAnimationActive={false}
							/>
							<Line
								dataKey="forecast"
								stroke="var(--brand)"
								strokeWidth={2}
								dot={false}
								isAnimationActive={false}
							/>
						</ComposedChart>
					</ResponsiveContainer>
				</div>
			</ChartCard>

			<ChartCard
				title="How well it forecasts, against last week's numbers"
				subtitle={`Forecasts from ${f.test.starts} weekly starting points between ${fmt.date(f.test.from)} and ${fmt.date(f.test.to)}, each scored on the ${f.horizon_days} days after it. The model was chosen on the half-year before, so these days played no part in the choice. Error is the average miss as a share of the volume.`}
				table={
					<NumbersTable
						head={["Model", "Half-year before (choice)"]}
						rows={Object.entries(f.validation).map(([m, w]) => [modelName(m), fmt.pct(w)])}
					/>
				}
			>
				<ScoreTable model={f.model} scores={model} baseline={baseline} />
				<p className="mt-4 text-muted-foreground text-sm">
					{`Overall the forecast was ${comparison(model.wape, baseline.wape)} repeating last week: it missed by ${fmt.pct(model.wape)} on average, against ${fmt.pct(baseline.wape)}. ${ahead} Holidays are not modelled, so a holiday's forecast is too high.`}
				</p>
			</ChartCard>
		</div>
	);
}

function ScoreTable({ model, scores, baseline }: { model: string; scores: Scores; baseline: Scores }) {
	const rows: [string, (s: Scores) => string][] = [
		["Error, all days", (s) => fmt.pct(s.wape)],
		["Error, 1 day ahead", (s) => fmt.pct(s.wape_day_1)],
		["Error, 7 days ahead", (s) => fmt.pct(s.wape_day_7)],
		["Error, 28 days ahead", (s) => fmt.pct(s.wape_day_28)],
		["Average miss, complaints a day", (s) => fmt.full(Math.round(s.mae))],
		["Actual days inside the range", (s) => fmt.pct(s.coverage)],
	];
	return (
		<div className="overflow-x-auto rounded-xl border">
			<table className="w-full text-sm">
				<caption className="sr-only">Forecast errors against the baseline on the test half-year</caption>
				<thead className="bg-muted/50 text-left text-muted-foreground">
					<tr>
						<th scope="col" className="px-3 py-2 font-medium">
							Measure
						</th>
						<th scope="col" className="px-3 py-2 text-right font-medium">
							{modelName(model)}
						</th>
						<th scope="col" className="px-3 py-2 text-right font-medium">
							{modelName("SeasonalNaive")}
						</th>
					</tr>
				</thead>
				<tbody>
					{rows.map(([label, show]) => (
						<tr key={label} className="border-t">
							<th scope="row" className="px-3 py-2 text-left font-normal">
								{label}
							</th>
							<td className="px-3 py-2 text-right tabular-nums">{show(scores)}</td>
							<td className="px-3 py-2 text-right tabular-nums">{show(baseline)}</td>
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}
