import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { fmt } from "#/lib/format";
import type { SiteData } from "#/lib/site-data";

type Key = "credit_bureaus" | "other_companies";
const SERIES: { key: Key; title: string; color: string; note: string }[] = [
	{
		key: "credit_bureaus",
		title: "The three credit bureaus",
		color: "var(--chart-2)",
		note: "Equifax, Experian and TransUnion. Most complaints name one of them, so they get their own chart.",
	},
	{
		key: "other_companies",
		title: "Every other company",
		color: "var(--chart-1)",
		note: "Banks, lenders, servicers, debt collectors, payment apps and more.",
	},
];

/**
 * Complaints per month since 2011, as two small multiples with their own scales: the bureaus are about
 * ten times bigger, so one shared axis would flatten everyone else (and two axes on one chart mislead).
 */
export function Monthly({ data }: { data: SiteData }) {
	// Leave out the current month: a few days of data would draw a false plunge at the end.
	const current = data.summary.snapshot_date.slice(0, 7);
	const complete = data.monthly.filter((m) => m.month.slice(0, 7) < current);
	const through = complete.at(-1)?.month;
	const months = complete.map((m) => ({
		month: m.month,
		credit_bureaus: m.credit_bureaus,
		other_companies: m.other_companies,
	}));
	return (
		<div className="grid gap-5 lg:grid-cols-2">
			{SERIES.map((s) => (
				<ChartCard
					key={s.key}
					title={s.title}
					subtitle={`${s.note} Complaints per month through ${through ? new Date(`${through}T00:00:00Z`).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }) : "last month"}; recent weeks are still arriving.`}
					table={
						<NumbersTable
							head={["Month", "Complaints"]}
							rows={months.map((m) => [m.month.slice(0, 7), fmt.full(m[s.key])])}
						/>
					}
				>
					<div className="h-56">
						<ResponsiveContainer width="100%" height="100%">
							<AreaChart data={months} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
								<CartesianGrid vertical={false} stroke="var(--border)" />
								<XAxis
									dataKey="month"
									tickFormatter={fmt.year}
									tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
									tickLine={false}
									axisLine={{ stroke: "var(--border)" }}
									minTickGap={40}
								/>
								<YAxis
									tickFormatter={fmt.compact}
									tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
									tickLine={false}
									axisLine={false}
									width={44}
								/>
								<Tooltip
									cursor={{ stroke: "var(--muted-foreground)", strokeWidth: 1 }}
									content={({ active, payload }) => {
										const d = payload?.[0]?.payload as (typeof months)[number] | undefined;
										if (!active || !d) return null;
										return (
											<Tip
												label={new Date(`${d.month}T00:00:00Z`).toLocaleDateString("en-US", {
													month: "long",
													year: "numeric",
													timeZone: "UTC",
												})}
												rows={[{ name: s.title, value: fmt.full(d[s.key]), color: s.color }]}
											/>
										);
									}}
								/>
								<Area
									type="monotone"
									dataKey={s.key}
									stroke={s.color}
									strokeWidth={2}
									fill={s.color}
									fillOpacity={0.1}
									activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
								/>
							</AreaChart>
						</ResponsiveContainer>
					</div>
				</ChartCard>
			))}
		</div>
	);
}
