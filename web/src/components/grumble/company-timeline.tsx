import {
	Area,
	AreaChart,
	CartesianGrid,
	ReferenceLine,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import type { Company } from "#/lib/company-data";
import { fmt } from "#/lib/format";

type Month = Company["months"][number];
type Key = "complaints" | "share" | "timely";

function shareFormat(n: number) {
	return `${(100 * n).toFixed(n < 0.001 ? 3 : 2)}%`;
}

const MEASURES: { key: Key; title: string; color: string; format: (n: number) => string }[] = [
	{ key: "complaints", title: "Complaints per month", color: "var(--chart-1)", format: fmt.compact },
	{ key: "share", title: "Share of all complaints", color: "var(--chart-2)", format: shareFormat },
	{ key: "timely", title: "Responses on time", color: "var(--chart-3)", format: fmt.pct },
];

const monthLabel = (iso: string) =>
	new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", {
		month: "long",
		year: "numeric",
		timeZone: "UTC",
	});

/** The first day of the month a date falls in, as the charts' months are written. */
const monthOf = (iso: string) => `${iso.slice(0, 7)}-01`;

/**
 * A company's complaints, share and timely-response rate by month, as three small charts on one time
 * axis, with a dashed line at the month of each enforcement action. Separate charts, not one chart with
 * three axes, because the three measures have nothing in common but time.
 */
export function CompanyTimeline({ company }: { company: Company }) {
	const months = company.months;
	const filed = company.actions
		.map((a) => a.filed_on)
		.filter((d): d is string => d !== null)
		.map(monthOf)
		.filter((m) => months.some((x) => x.month === m));
	const first = months.at(0);
	const latest = months.at(-1);
	if (!first || !latest) {
		return <p className="text-muted-foreground">No complaints are recorded under this company's names.</p>;
	}
	return (
		<ChartCard
			title="Complaints, share and timely responses"
			subtitle={`By month, ${monthLabel(first.month)} to ${monthLabel(latest.month)}. Dashed lines mark the month of each enforcement action.`}
			table={
				<NumbersTable
					head={["Month", "Complaints", "Share of all", "On time", "Action filed"]}
					rows={months.map((m) => [
						m.month.slice(0, 7),
						fmt.full(m.complaints),
						shareFormat(m.share),
						m.timely === null ? "–" : fmt.pct(m.timely),
						filed.includes(m.month) ? "yes" : "",
					])}
				/>
			}
		>
			<div className="space-y-6">
				{MEASURES.map((s, i) => (
					<div key={s.key}>
						<p className="text-[13px] font-medium text-muted-foreground">{s.title}</p>
						{s.key === "timely" && (
							<p className="mb-1 text-[13px] text-muted-foreground">
								The CFPB counts a response as on time if the company answers within 15 days.
							</p>
						)}
						<div className={i === MEASURES.length - 1 ? "h-40" : "h-32"}>
							<ResponsiveContainer width="100%" height="100%">
								<AreaChart data={months} syncId="company" margin={{ top: 6, right: 8, bottom: 0, left: 0 }}>
									<CartesianGrid vertical={false} stroke="var(--border)" />
									<XAxis
										dataKey="month"
										tickFormatter={fmt.year}
										tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
										tickLine={false}
										axisLine={{ stroke: "var(--border)" }}
										minTickGap={40}
										hide={i < MEASURES.length - 1}
									/>
									<YAxis
										tickFormatter={s.format}
										tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
										tickLine={false}
										axisLine={false}
										width={56}
										domain={s.key === "timely" ? [0, 1] : [0, "auto"]}
									/>
									{filed.map((m) => (
										<ReferenceLine key={m} x={m} stroke="var(--muted-foreground)" strokeDasharray="4 4" />
									))}
									<Tooltip
										cursor={{ stroke: "var(--muted-foreground)", strokeWidth: 1 }}
										content={({ active, payload }) => {
											const d = payload?.[0]?.payload as Month | undefined;
											if (!active || !d) return null;
											const value = d[s.key];
											return (
												<Tip
													label={`${monthLabel(d.month)}${filed.includes(d.month) ? " · action filed" : ""}`}
													rows={[
														{ name: s.title, value: value === null ? "–" : s.format(value), color: s.color },
													]}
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
										connectNulls={false}
										activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
									/>
								</AreaChart>
							</ResponsiveContainer>
						</div>
					</div>
				))}
			</div>
		</ChartCard>
	);
}
