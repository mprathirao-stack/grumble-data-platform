import { useState } from "react";
import {
	Bar,
	BarChart,
	CartesianGrid,
	LabelList,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { NotYet } from "#/components/grumble/coming-soon";
import { Button } from "#/components/ui/button";
import { fmt } from "#/lib/format";
import { shortName, tidyName } from "#/lib/names";
import type { SiteData } from "#/lib/site-data";

type Fair = NonNullable<SiteData["fair"]>;
type States = NonNullable<Fair["states"]>;
type Banks = NonNullable<Fair["banks"]>;
type StateRow = States["states"][number];

/** Five shades of one colour, lightest for the lowest rates (a sequential scale). The darkest is
 * capped so the state's label, in the page's text colour, stays readable on every tile. */
const SHADES = [10, 22, 34, 46, 58];

/** Cut points that put about the same number of states in each shade (quintiles). */
function breaks(values: number[]): number[] {
	const sorted = [...values].sort((a, b) => a - b);
	return [1, 2, 3, 4].map((k) => sorted[Math.floor((k * sorted.length) / 5)] ?? 0);
}

function shadeOf(value: number, cuts: number[]): number {
	return cuts.filter((c) => value >= c).length;
}

function StateMap({ data }: { data: States }) {
	const [withBureaus, setWithBureaus] = useState(false);
	const rate = (s: StateRow) => (withBureaus ? s.per_100k : s.per_100k_not_bureaus);
	const cuts = breaks(data.states.map(rate));
	const ranked = [...data.states].sort((a, b) => rate(b) - rate(a));
	const top = ranked.slice(0, 3).map((s) => `${s.name} (${fmt.full(Math.round(rate(s)))})`);
	return (
		<ChartCard
			title={`Complaints per 100,000 people, ${data.year}`}
			subtitle={`By the state the consumer gave, against the Census Bureau's population estimate for July ${data.year}. Highest: ${top.join(", ")}.`}
			table={
				<NumbersTable
					head={[
						"State",
						"People",
						"Complaints",
						"Per 100,000",
						"Without the bureaus",
						"Per 100,000 without them",
					]}
					rows={ranked.map((s) => [
						s.name,
						fmt.full(s.population),
						fmt.full(s.complaints),
						fmt.full(Math.round(s.per_100k)),
						fmt.full(s.complaints_not_bureaus),
						fmt.full(Math.round(s.per_100k_not_bureaus)),
					])}
				/>
			}
		>
			<fieldset className="flex flex-wrap items-center gap-2">
				<legend className="sr-only">Which complaints to count</legend>
				<Button
					size="sm"
					variant={withBureaus ? "outline" : "default"}
					aria-pressed={!withBureaus}
					onClick={() => setWithBureaus(false)}
				>
					Without the credit bureaus
				</Button>
				<Button
					size="sm"
					variant={withBureaus ? "default" : "outline"}
					aria-pressed={withBureaus}
					onClick={() => setWithBureaus(true)}
				>
					All complaints
				</Button>
			</fieldset>
			<ul
				aria-label="Tile map of the states"
				className="mt-5 grid max-w-[720px] gap-1"
				style={{ gridTemplateColumns: "repeat(12, minmax(0, 1fr))" }}
			>
				{data.states.map((s) => {
					const shade = shadeOf(rate(s), cuts);
					return (
						<li
							key={s.state}
							title={`${s.name}: ${fmt.full(Math.round(rate(s)))} per 100,000`}
							aria-label={`${s.name}: ${fmt.full(Math.round(rate(s)))} complaints per 100,000 people`}
							className="flex aspect-square flex-col items-center justify-center rounded-md text-[11px] leading-tight sm:text-xs"
							style={{
								gridRow: s.row + 1,
								gridColumn: s.col + 1,
								background: `color-mix(in oklab, var(--chart-1) ${SHADES[shade]}%, var(--card))`,
							}}
						>
							<span className="font-semibold">{s.state}</span>
							<span className="hidden tabular-nums md:block">{fmt.compact(Math.round(rate(s)))}</span>
						</li>
					);
				})}
			</ul>
			<div
				className="mt-4 flex flex-wrap items-center gap-3 text-[12px] text-muted-foreground"
				aria-hidden="true"
			>
				{SHADES.map((pct, i) => (
					<span key={pct} className="flex items-center gap-1.5">
						<span
							className="size-3 rounded-sm"
							style={{ background: `color-mix(in oklab, var(--chart-1) ${pct}%, var(--card))` }}
						/>
						{i === 0
							? `under ${fmt.full(Math.round(cuts[0] ?? 0))}`
							: i === 4
								? `${fmt.full(Math.round(cuts[3] ?? 0))} or more`
								: `${fmt.full(Math.round(cuts[i - 1] ?? 0))}–${fmt.full(Math.round(cuts[i] ?? 0))}`}
					</span>
				))}
			</div>
		</ChartCard>
	);
}

type BankRow = Banks["banks"][number] & { label: string };

function BankChart({ data }: { data: Banks }) {
	const rows: BankRow[] = [...data.banks]
		.sort((a, b) => b.per_billion - a.per_billion)
		.map((b) => ({ ...b, label: shortName(b.name) }));
	const billions = (usd: number) => `$${fmt.full(Math.round(usd / 1e9))} billion`;
	return (
		<ChartCard
			title="Complaints per $1 billion of deposits, the largest banks"
			subtitle={`Complaints from ${fmt.date(data.from).replace(/ \d+,/, "")} to ${fmt.date(data.to).replace(/ \d+,/, "")}, against deposits on ${fmt.date(data.deposits_as_of)} (FDIC). Each bank's holding company, so its card and mortgage arms count with it.`}
			table={
				<NumbersTable
					head={["Bank", "Deposits", "Complaints", "Per $1 billion", "Complaint names counted"]}
					rows={rows.map((b) => [
						tidyName(b.name),
						billions(b.deposits_usd),
						fmt.full(b.complaints),
						b.per_billion.toFixed(1),
						b.complaint_names.map(tidyName).join("; "),
					])}
				/>
			}
		>
			<div style={{ height: 28 * rows.length + 40 }}>
				<ResponsiveContainer width="100%" height="100%">
					<BarChart data={rows} layout="vertical" margin={{ top: 0, right: 40, bottom: 0, left: 0 }}>
						<CartesianGrid horizontal={false} stroke="var(--border)" />
						<XAxis
							type="number"
							tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={{ stroke: "var(--border)" }}
						/>
						<YAxis
							type="category"
							dataKey="label"
							width={170}
							interval={0}
							tick={{ fill: "var(--foreground)", fontSize: 12 }}
							tickLine={false}
							axisLine={false}
						/>
						<Tooltip
							cursor={{ fill: "var(--muted)" }}
							content={({ active, payload }) => {
								const b = payload?.[0]?.payload as BankRow | undefined;
								if (!active || !b) return null;
								return (
									<Tip
										label={tidyName(b.name)}
										rows={[
											{ name: "Per $1 billion", value: b.per_billion.toFixed(1), color: "var(--chart-2)" },
											{ name: "Complaints", value: fmt.full(b.complaints) },
											{ name: "Deposits", value: billions(b.deposits_usd) },
										]}
									/>
								);
							}}
						/>
						<Bar dataKey="per_billion" fill="var(--chart-2)" radius={[0, 4, 4, 0]}>
							<LabelList
								dataKey="per_billion"
								position="right"
								formatter={(v: unknown) => (typeof v === "number" ? v.toFixed(1) : "")}
								style={{ fill: "var(--muted-foreground)", fontSize: 12 }}
							/>
						</Bar>
					</BarChart>
				</ResponsiveContainer>
			</div>
		</ChartCard>
	);
}

/**
 * Complaints scaled to size: states per 100,000 people, banks per $1 billion of deposits. Raw counts
 * would mostly rank states and banks by how big they are.
 */
export function FairComparisons({ fair }: { fair: Fair }) {
	return (
		<div className="space-y-8">
			{fair.states ? (
				<StateMap data={fair.states} />
			) : (
				<NotYet>State populations arrive with the next daily run.</NotYet>
			)}
			{fair.banks ? (
				<>
					<BankChart data={fair.banks} />
					<p className="max-w-3xl text-[13px] text-muted-foreground leading-relaxed">
						The {fair.banks.banks.length} largest banks by deposits whose complaints could be matched by name,
						each with at least {fair.banks.min_complaints} complaints in the 12 months. Deposits are a rough
						measure of a bank's size; banks with the same deposits can serve very different customers and
						products, and a bank with many card or auto loan customers can have few deposits from them. This
						is not a ranking of conduct. Complaints filed under a name the match misses are not counted, and
						the credit bureaus are left out.
					</p>
				</>
			) : (
				<NotYet>Bank deposits arrive with the next daily run.</NotYet>
			)}
		</div>
	);
}
