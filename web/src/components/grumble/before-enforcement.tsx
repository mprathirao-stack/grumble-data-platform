import {
	Area,
	CartesianGrid,
	ComposedChart,
	Line,
	ReferenceLine,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { fmt } from "#/lib/format";
import { tidyName } from "#/lib/names";
import type { SiteData } from "#/lib/site-data";

type Study = NonNullable<SiteData["before_enforcement"]>;
type Change = NonNullable<Study["before"]>;

const signed = (n: number) => `${n > 0 ? "+" : ""}${fmt.pct(n)}`;
const month = (k: number) => (k === 0 ? "Filing month" : `${k > 0 ? "+" : ""}${k} months`);

function Stat({ label, change, events }: { label: string; change: Change; events: number }) {
	return (
		<div className="reveal rounded-3xl border bg-card p-6 shadow-sm">
			<p className="text-[13px] text-muted-foreground">{label}</p>
			<p className="mt-2 font-semibold text-3xl tabular-nums tracking-tight">{signed(change.mean)}</p>
			<p className="mt-1 text-[13px] text-muted-foreground">
				Average against peers; 95% interval {signed(change.low)} to {signed(change.high)}. The typical company
				(the median): {signed(change.median)}. {change.rose} of {events} rose.
			</p>
		</div>
	);
}

/**
 * Complaints before and after each enforcement action, against size-matched peers that faced no action.
 * The band is a 95% bootstrap interval; every action is listed in the table view.
 */
export function BeforeEnforcement({ study }: { study: Study }) {
	if (!study.before || !study.after) {
		return <p className="text-muted-foreground">No action has enough complaint history to study yet.</p>;
	}
	const curve = study.curve.map((c) => {
		const band: [number, number] = [c.low, c.high];
		return { ...c, band };
	});
	const misses = study.by_event.filter((e) => e.before <= 0).length;
	// Companies whose complaints fell by more than half: a few of these pull the average down.
	const collapsed = study.by_event.filter((e) => e.before <= -0.5);
	const median = study.before.median;
	return (
		<div className="space-y-5">
			<p className="reveal max-w-3xl text-lg leading-relaxed">
				{Math.abs(median) < 0.1 ? "No sign of a rise. " : ""}In the year before an action, the typical
				company's complaints moved with its peers' (median {signed(median)}), and {misses} of {study.events}{" "}
				had no rise at all.
				{collapsed.length > 0 &&
					` The average, ${signed(study.before.mean)}, is lower because the complaints of ${collapsed.length} ${collapsed.length === 1 ? "company" : "companies"} fell by more than half: ${collapsed.map((e) => tidyName(e.company)).join("; ")}. The data doesn't say why; a company winding down, or complaints filed under a name the match doesn't cover, would both look like this.`}
			</p>
			<p className="reveal max-w-3xl text-[13px] text-muted-foreground leading-relaxed">
				Peers are the similar companies that faced no action. The 95% interval shows how far an average could
				move by chance alone: when it includes 0%, there may be no real change. The median is the company in
				the middle, which a few extreme cases can't pull up or down.
			</p>
			<div className="grid gap-5 md:grid-cols-2">
				<Stat label="The year before the action" change={study.before} events={study.events} />
				<Stat label="The year after the action" change={study.after} events={study.events} />
			</div>
			<ChartCard
				title="Complaints around the filing, against peer companies"
				subtitle={`${study.actions} actions, months relative to the filing. 0% means the company moved like its peers; the band is the 95% interval. ${misses} of ${study.events} had no rise in the year before.`}
				table={
					<NumbersTable
						head={["Company", "Filed", "Year before", "Year after", "Baseline complaints"]}
						rows={study.by_event.map((e) => [
							`${tidyName(e.company)} (${e.action})`,
							e.filed_on,
							signed(e.before),
							signed(e.after),
							fmt.full(e.baseline_complaints),
						])}
					/>
				}
			>
				<div className="h-64">
					<ResponsiveContainer width="100%" height="100%">
						<ComposedChart data={curve} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
							<CartesianGrid vertical={false} stroke="var(--border)" />
							<XAxis
								dataKey="month"
								type="number"
								domain={[-24, 12]}
								ticks={[-24, -18, -12, -6, 0, 6, 12]}
								tickFormatter={(k: number) => (k === 0 ? "Filed" : `${k > 0 ? "+" : ""}${k}`)}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={{ stroke: "var(--border)" }}
							/>
							<YAxis
								tickFormatter={(n: number) => signed(n)}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={false}
								width={52}
							/>
							<ReferenceLine y={0} stroke="var(--muted-foreground)" />
							<ReferenceLine x={0} stroke="var(--muted-foreground)" strokeDasharray="4 4" />
							<Tooltip
								cursor={{ stroke: "var(--muted-foreground)", strokeWidth: 1 }}
								content={({ active, payload }) => {
									const d = payload?.[0]?.payload as (typeof curve)[number] | undefined;
									if (!active || !d) return null;
									return (
										<Tip
											label={month(d.month)}
											rows={[
												{ name: "Against peers", value: signed(d.change), color: "var(--chart-1)" },
												{ name: "95% interval", value: `${signed(d.low)} to ${signed(d.high)}` },
											]}
										/>
									);
								}}
							/>
							<Area
								dataKey="band"
								stroke="none"
								fill="var(--chart-1)"
								fillOpacity={0.15}
								isAnimationActive={false}
							/>
							<Line
								dataKey="change"
								stroke="var(--chart-1)"
								strokeWidth={2}
								dot={false}
								activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
							/>
						</ComposedChart>
					</ResponsiveContainer>
				</div>
			</ChartCard>
		</div>
	);
}
