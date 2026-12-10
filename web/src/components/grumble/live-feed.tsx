import { CheckCircle2, CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { fmt } from "#/lib/format";
import type { SiteData } from "#/lib/site-data";
import { ChartCard, NumbersTable } from "./chart-bits";

type Feed = NonNullable<SiteData["api"]>;
type Cell = Feed["arrivals"][number];

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const HOURS = Array.from({ length: 24 }, (_, h) => h);

/** "3 p.m." style hour labels; `short` gives "3p" for the axis. */
function hourLabel(h: number, short = false): string {
	const n = h % 12 === 0 ? 12 : h % 12;
	if (short) return `${n}${h < 12 ? "a" : "p"}`;
	return `${n} ${h < 12 ? "a.m." : "p.m."}`;
}

/**
 * The daily API pull: how it checks out against the bulk file, the CFPB's own health flags, and
 * when complaints arrive (the time of day is only in the API).
 */
export function LiveFeed({ feed }: { feed: Feed | null }) {
	if (!feed) {
		return (
			<p className="reveal rounded-3xl border bg-card p-7 text-muted-foreground">
				No API pull has been published yet. Run <code>uv run grumble api</code> to add one.
			</p>
		);
	}
	return (
		<div className="space-y-5">
			<Reconciliation feed={feed} />
			<Arrivals arrivals={feed.arrivals} />
		</div>
	);
}

function Reconciliation({ feed }: { feed: Feed }) {
	const r = feed.reconciliation;
	const missing = r.api_only + r.bulk_only;
	const healthy = !feed.status.is_data_stale && !feed.status.has_data_issue;
	const tiles = [
		{
			label: "Checked in both",
			value: fmt.full(r.in_both),
			note:
				r.days_from && r.days_to ? `received ${fmt.shortDay(r.days_from)} to ${fmt.shortDay(r.days_to)}` : "",
		},
		{ label: "Missing from one side", value: fmt.full(missing), note: "in one download, not the other" },
		{
			label: "Dates that disagree",
			value: fmt.full(r.date_mismatch),
			note: "must be zero: the build fails otherwise",
		},
		{
			label: "Responses that differ",
			value: fmt.full(r.response_differs),
			note: "the company answered in between",
		},
	];
	return (
		<div className="space-y-3">
			<dl className="reveal grid grid-cols-2 gap-3 lg:grid-cols-4">
				{tiles.map((t) => (
					<div key={t.label} className="rounded-2xl border bg-card px-5 py-4 shadow-sm">
						<dt className="text-[13px] font-semibold text-muted-foreground">{t.label}</dt>
						<dd className="mt-1 font-semibold text-2xl tracking-tight tabular-nums">{t.value}</dd>
						<dd className="text-[12px] text-muted-foreground">{t.note}</dd>
					</div>
				))}
			</dl>
			<p className="reveal flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted-foreground">
				{healthy ? (
					<CheckCircle2 className="size-4 text-chart-1" aria-hidden="true" />
				) : (
					<CircleAlert className="size-4 text-destructive" aria-hidden="true" />
				)}
				<span className="font-semibold text-foreground">
					{healthy ? "The CFPB reports its data as fresh" : "The CFPB flags a problem with its data"}
				</span>
				<span>
					{fmt.full(feed.complaints)} complaints pulled, received {fmt.date(feed.window_from)} to{" "}
					{fmt.date(feed.window_to)}
				</span>
			</p>
		</div>
	);
}

function Arrivals({ arrivals }: { arrivals: Cell[] }) {
	const at = new Map(arrivals.map((c) => [`${c.weekday}-${c.hour}`, c.per_day]));
	const value = (weekday: number, hour: number) => at.get(`${weekday}-${hour}`) ?? 0;
	const max = Math.max(1, ...arrivals.map((c) => c.per_day));
	const busiest = arrivals.reduce<Cell | undefined>(
		(a, c) => (!a || c.per_day > a.per_day ? c : a),
		undefined,
	);
	const describe = (c: Cell) =>
		`${WEEKDAYS[c.weekday - 1]}, ${hourLabel(c.hour)} to ${hourLabel((c.hour + 1) % 24)}: about ${fmt.full(Math.round(c.per_day))} complaints an hour`;

	return (
		<ChartCard
			title="When complaints arrive"
			subtitle="Average complaints per hour, by weekday and hour in US Eastern time, over the whole days in the latest 30-day pull. The stronger the blue, the more complaints."
			table={
				<NumbersTable
					head={["Hour (Eastern)", ...WEEKDAYS.map((d) => d.slice(0, 3))]}
					rows={HOURS.map((h) => [
						hourLabel(h),
						...WEEKDAYS.map((_, i) => fmt.full(Math.round(value(i + 1, h)))),
					])}
				/>
			}
		>
			<p className="mb-4 min-h-5 text-[13px]" aria-hidden="true">
				{busiest && (
					<>
						<span className="text-muted-foreground">Busiest: </span>
						<span className="font-semibold">{describe(busiest)}</span>
						<span className="text-muted-foreground"> · hover a square for its hour</span>
					</>
				)}
			</p>
			<div
				role="img"
				aria-label={`Heat map of complaints by weekday and hour.${busiest ? ` Busiest: ${describe(busiest)}.` : ""} The table below has every value.`}
				className="grid gap-[2px]"
				style={{ gridTemplateColumns: "2.5rem repeat(24, minmax(0, 1fr))" }}
			>
				{WEEKDAYS.map((day, i) => (
					<Row key={day} day={day}>
						{HOURS.map((h) => {
							const v = value(i + 1, h);
							return (
								<span
									key={h}
									className="aspect-square rounded-[4px] transition-opacity hover:ring-2 hover:ring-foreground/60"
									style={{
										// one hue, light to dark: the colour fades toward the card, never into another hue
										background: `color-mix(in srgb, var(--chart-5) ${Math.round(8 + (92 * v) / max)}%, transparent)`,
									}}
									// the browser's own tooltip on hover; the table view has every value for keyboards
									title={describe({ weekday: i + 1, hour: h, per_day: v })}
								/>
							);
						})}
					</Row>
				))}
				<span />
				{HOURS.map((h) => (
					<span key={h} className="pt-1 text-center text-[11px] text-muted-foreground tabular-nums">
						{h % 3 === 0 ? hourLabel(h, true) : ""}
					</span>
				))}
			</div>
			<div className="mt-4 flex items-center gap-2 text-[12px] text-muted-foreground" aria-hidden="true">
				<span>Fewer</span>
				<span
					className="h-2 w-32 rounded-full"
					style={{
						background:
							"linear-gradient(to right, color-mix(in srgb, var(--chart-5) 8%, transparent), var(--chart-5))",
					}}
				/>
				<span>More (up to {fmt.full(Math.round(max))} an hour)</span>
			</div>
		</ChartCard>
	);
}

function Row({ day, children }: { day: string; children: ReactNode }) {
	return (
		<>
			<span className="self-center pr-2 text-[12px] text-muted-foreground">{day.slice(0, 3)}</span>
			{children}
		</>
	);
}
