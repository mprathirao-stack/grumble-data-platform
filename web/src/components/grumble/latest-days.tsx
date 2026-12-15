import {
	Bar,
	BarChart,
	CartesianGrid,
	ReferenceArea,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { fmt } from "#/lib/format";
import { ARRIVING_DAYS, daysBetween, type SiteData } from "#/lib/site-data";

/** Complaints received per day, last 60 days, with the still-arriving window shaded. */
export function LatestDays({ data }: { data: SiteData }) {
	const byDay = new Map<string, number>();
	for (const r of data.latest_days) byDay.set(r.day, (byDay.get(r.day) ?? 0) + r.complaints);
	const snapshot = data.summary.snapshot_date;
	const days = [...byDay.entries()]
		.sort(([a], [b]) => a.localeCompare(b))
		.map(([day, complaints]) => ({ day, complaints, arriving: daysBetween(day, snapshot) < ARRIVING_DAYS }));
	const firstArriving = days.find((d) => d.arriving)?.day;
	const last = days.at(-1)?.day;

	return (
		<ChartCard
			title="Complaints received per day"
			subtitle={
				<>
					Last 60 days, all companies. The shaded days are{" "}
					<span className="font-semibold text-foreground">still arriving</span>: the CFPB publishes a
					complaint once the company responds or 15 days pass, so these bars keep growing for about three
					weeks.
				</>
			}
			table={
				<NumbersTable
					head={["Day", "Complaints", "Complete?"]}
					rows={days.map((d) => [d.day, fmt.full(d.complaints), d.arriving ? "still arriving" : "yes"])}
				/>
			}
		>
			<div className="h-72">
				<ResponsiveContainer width="100%" height="100%">
					<BarChart data={days} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
						<CartesianGrid vertical={false} stroke="var(--border)" />
						{firstArriving && last && (
							<ReferenceArea
								x1={firstArriving}
								x2={last}
								fill="var(--arriving)"
								stroke="none"
								ifOverflow="extendDomain"
								label={{
									value: "still arriving",
									position: "insideTopRight",
									fill: "var(--muted-foreground)",
									fontSize: 12,
								}}
							/>
						)}
						<XAxis
							dataKey="day"
							tickFormatter={fmt.shortDay}
							tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={{ stroke: "var(--border)" }}
							minTickGap={24}
						/>
						<YAxis
							tickFormatter={fmt.compact}
							tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={false}
							width={44}
						/>
						<Tooltip
							cursor={{ fill: "var(--muted)" }}
							content={({ active, payload }) => {
								const d = payload?.[0]?.payload as (typeof days)[number] | undefined;
								if (!active || !d) return null;
								return (
									<Tip
										label={`${fmt.date(d.day)}${d.arriving ? " · still arriving" : ""}`}
										rows={[{ name: "Complaints", value: fmt.full(d.complaints), color: "var(--chart-5)" }]}
									/>
								);
							}}
						/>
						<Bar dataKey="complaints" fill="var(--chart-5)" radius={[4, 4, 0, 0]} maxBarSize={24} />
					</BarChart>
				</ResponsiveContainer>
			</div>
		</ChartCard>
	);
}
