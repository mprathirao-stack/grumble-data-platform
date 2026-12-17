import { createFileRoute, Link } from "@tanstack/react-router";
import {
	Bar,
	BarChart,
	CartesianGrid,
	Cell,
	LabelList,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { z } from "zod";
import { ChartCard, NumbersTable, Tip } from "#/components/grumble/chart-bits";
import { NotYet } from "#/components/grumble/coming-soon";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import {
	breakdown,
	bureauShare,
	type Cube,
	type DimensionName,
	type Filters,
	type Totals,
	timelyRate,
	totals,
	useCube,
} from "#/lib/dashboard-data";
import { fmt } from "#/lib/format";
import { useReveal } from "#/lib/motion";
import { shortName, tidyName } from "#/lib/names";

// Filters live in the address, so a filtered view can be shared. Anything malformed is dropped.
const optionalText = z.string().min(1).optional().catch(undefined);
const Search = z.object({
	from: z.number().int().optional().catch(undefined),
	to: z.number().int().optional().catch(undefined),
	product: optionalText,
	state: optionalText,
	company: optionalText,
});
type Search = z.infer<typeof Search>;

export const Route = createFileRoute("/dashboard")({
	validateSearch: Search,
	head: () => ({
		meta: [
			{ title: "Dashboard · Grumble" },
			{
				name: "description",
				content:
					"Complaints, on-time responses and the credit bureaus' share, filtered by year, product, state and company, from Grumble's semantic layer.",
			},
		],
	}),
	component: DashboardPage,
});

function DashboardPage() {
	useReveal();
	const cube = useCube();
	return (
		<Section>
			<PageHeader
				code="dashboard"
				eyebrow="Dashboard"
				title="Complaints by year, product, state and company"
				lead="Pick a year, product, state or company to see how many complaints it has, how many were answered on time and what share are about a credit bureau. A complaint is one person's account, not a finding about a company."
				how="Each of the three measures is defined once, in a shared set of definitions called a semantic layer. The rest of the site uses the same ones, so two pages can't disagree about a number. Rates are worked out from the counts you select, because averaging ready-made rates would weigh small groups the same as large ones."
			/>
			<div className="mt-10">
				{cube.status === "loading" && (
					<p role="status" className="text-muted-foreground">
						Loading the data…
					</p>
				)}
				{cube.status === "missing" && <NotYet>The dashboard's data arrives with the next daily run.</NotYet>}
				{cube.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the dashboard's data: {cube.message}
					</p>
				)}
				{cube.status === "ready" && <Dashboard cube={cube.data} />}
			</div>
		</Section>
	);
}

function toFilters(s: Search): Filters {
	return {
		from: s.from === undefined ? undefined : String(s.from),
		to: s.to === undefined ? undefined : String(s.to),
		product_family: s.product,
		state: s.state,
		company: s.company,
	};
}

function Dashboard({ cube }: { cube: Cube }) {
	const search = Route.useSearch();
	const navigate = Route.useNavigate();
	const filters = toFilters(search);
	const set = (patch: Partial<Search>) =>
		navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true });
	const t = totals(cube, filters);
	const filtered = Object.values(search).some((v) => v !== undefined);
	const years = cube.dimensions.year.values;
	const lastYear = years.at(-1);
	return (
		<div className="space-y-8">
			<div className="rounded-3xl border bg-card p-5 shadow-sm">
				<div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[repeat(2,minmax(0,7rem))_repeat(3,minmax(0,1fr))]">
					<Choice
						id="from"
						label="From"
						value={filters.from ?? ""}
						options={years}
						all="First year"
						onChange={(v) => set({ from: v ? Number(v) : undefined })}
					/>
					<Choice
						id="to"
						label="To"
						value={filters.to ?? ""}
						options={years}
						all="Latest"
						onChange={(v) => set({ to: v ? Number(v) : undefined })}
					/>
					<Choice
						id="product"
						label="Product"
						value={filters.product_family ?? ""}
						options={cube.dimensions.product_family.values}
						all="All products"
						onChange={(v) => set({ product: v || undefined })}
					/>
					<Choice
						id="state"
						label="State"
						value={filters.state ?? ""}
						options={cube.dimensions.state.values}
						all="All states"
						onChange={(v) => set({ state: v || undefined })}
					/>
					<Choice
						id="company"
						label="Company"
						value={filters.company ?? ""}
						options={cube.dimensions.company.values}
						all="All companies"
						show={tidyName}
						onChange={(v) => set({ company: v || undefined })}
					/>
				</div>
				<p className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-muted-foreground">
					<span>
						Companies outside the {cube.top_companies} with the most complaints are grouped as "All other
						companies". {lastYear} is the year so far.
					</span>
					{filtered && (
						<Link
							to="/dashboard"
							search={{}}
							className="font-medium text-foreground underline underline-offset-4"
						>
							Clear the filters
						</Link>
					)}
				</p>
			</div>

			<dl className="grid gap-4 sm:grid-cols-3" aria-label="Metrics for the selection">
				<Metric label="Complaints" value={fmt.full(t.complaints)} />
				<Metric
					label="Answered on time"
					value={pctOrDash(timelyRate(t))}
					note={`${fmt.full(t.timely)} of ${fmt.full(t.responses)} complaints. On time means answered within 15 days.`}
				/>
				<Metric
					label="About the credit bureaus"
					value={pctOrDash(bureauShare(t))}
					note={`${fmt.full(t.bureaus)} complaints`}
				/>
			</dl>

			{t.complaints === 0 ? (
				<p role="status" className="rounded-3xl border bg-card p-6 text-muted-foreground">
					No complaints match this selection.
				</p>
			) : (
				<div className="grid gap-6 lg:grid-cols-2">
					<Breakdown
						cube={cube}
						filters={filters}
						by="year"
						title="Complaints per year"
						selected={
							filters.from || filters.to
								? (y) => y >= (filters.from ?? y) && y <= (filters.to ?? y)
								: undefined
						}
					/>
					<Breakdown
						cube={cube}
						filters={filters}
						by="product_family"
						title="By product"
						selected={pick(filters.product_family)}
					/>
					<Breakdown
						cube={cube}
						filters={filters}
						by="state"
						title="States by number of complaints"
						selected={pick(filters.state)}
						top={12}
					/>
					<Breakdown
						cube={cube}
						filters={filters}
						by="company"
						title="Companies by number of complaints"
						selected={pick(filters.company)}
						top={12}
						show={(name) => shortName(tidyName(name))}
					/>
				</div>
			)}
		</div>
	);
}

/** Highlight one chosen value, or nothing when the filter is off. */
const pick = (chosen: string | undefined) => (chosen === undefined ? undefined : (v: string) => v === chosen);

const pctOrDash = (x: number | null) => (x === null ? "–" : fmt.pct(x));

function Choice({
	id,
	label,
	value,
	options,
	all,
	onChange,
	show = (v) => v,
}: {
	id: string;
	label: string;
	value: string;
	options: string[];
	all: string;
	onChange: (value: string) => void;
	show?: (value: string) => string;
}) {
	return (
		<div className="min-w-0">
			<label htmlFor={`filter-${id}`} className="font-medium text-[13px] text-muted-foreground">
				{label}
			</label>
			<select
				id={`filter-${id}`}
				value={value}
				onChange={(e) => onChange(e.target.value)}
				className="mt-1.5 w-full rounded-xl border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
			>
				<option value="">{all}</option>
				{options.map((o) => (
					<option key={o} value={o}>
						{show(o)}
					</option>
				))}
			</select>
		</div>
	);
}

function Metric({ label, value, note }: { label: string; value: string; note?: string }) {
	return (
		<div className="rounded-3xl border bg-card p-5 shadow-sm">
			<dt className="font-semibold text-[13px] text-muted-foreground">{label}</dt>
			<dd className="mt-1 font-semibold text-3xl tracking-tight tabular-nums">{value}</dd>
			{note && <dd className="mt-1 text-[12px] text-muted-foreground">{note}</dd>}
		</div>
	);
}

type Row = { label: string; value: string; totals: Totals; selected: boolean };

function Breakdown({
	cube,
	filters,
	by,
	title,
	selected,
	top,
	show = (v) => v,
}: {
	cube: Cube;
	filters: Filters;
	by: DimensionName;
	title: string;
	selected: ((value: string) => boolean) | undefined;
	top?: number;
	show?: (value: string) => string;
}) {
	const all = breakdown(cube, filters, by);
	const rows: Row[] = (top ? all.slice(0, top) : all).map((r) => ({
		label: show(r.value),
		value: r.value,
		totals: r.totals,
		selected: selected?.(r.value) === true,
	}));
	const vertical = by !== "year";
	const tip = ({ active, payload }: { active?: boolean; payload?: readonly { payload?: unknown }[] }) => {
		const r = payload?.[0]?.payload as Row | undefined;
		if (!active || !r) return null;
		return (
			<Tip
				label={by === "company" ? tidyName(r.value) : r.value}
				rows={[
					{ name: "Complaints", value: fmt.full(r.totals.complaints), color: "var(--chart-1)" },
					{ name: "Answered on time", value: pctOrDash(timelyRate(r.totals)) },
				]}
			/>
		);
	};
	return (
		<ChartCard
			title={title}
			subtitle={
				selected
					? by === "year"
						? "Every year under the other filters; the selected years are highlighted."
						: "Under the other filters; the selected one is highlighted."
					: top && all.length > top
						? `The ${top} with the most complaints under the filters, of ${all.length}.`
						: undefined
			}
			table={
				<NumbersTable
					head={[
						by === "year"
							? "Year"
							: by === "product_family"
								? "Product"
								: by === "state"
									? "State"
									: "Company",
						"Complaints",
						"Answered on time",
						"About the credit bureaus",
					]}
					rows={all.map((r) => [
						by === "company" ? tidyName(r.value) : r.value,
						fmt.full(r.totals.complaints),
						pctOrDash(timelyRate(r.totals)),
						pctOrDash(bureauShare(r.totals)),
					])}
				/>
			}
		>
			<div style={{ height: vertical ? 26 * rows.length + 30 : 260 }}>
				<ResponsiveContainer width="100%" height="100%">
					{vertical ? (
						<BarChart data={rows} layout="vertical" margin={{ top: 0, right: 56, bottom: 0, left: 0 }}>
							<CartesianGrid horizontal={false} stroke="var(--border)" />
							<XAxis
								type="number"
								tickFormatter={fmt.compact}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={{ stroke: "var(--border)" }}
							/>
							<YAxis
								type="category"
								dataKey="label"
								width={by === "state" ? 60 : 170}
								interval={0}
								tick={{ fill: "var(--foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={false}
							/>
							<Tooltip cursor={{ fill: "var(--muted)" }} content={tip} />
							<Bar dataKey="totals.complaints" radius={[0, 4, 4, 0]} isAnimationActive={false}>
								{rows.map((r) => (
									<Cell key={r.value} fill={r.selected ? "var(--brand)" : "var(--chart-1)"} />
								))}
								<LabelList
									dataKey="totals.complaints"
									position="right"
									formatter={(v: unknown) => (typeof v === "number" ? fmt.compact(v) : "")}
									style={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								/>
							</Bar>
						</BarChart>
					) : (
						<BarChart data={rows} margin={{ top: 10, right: 0, bottom: 0, left: 0 }}>
							<CartesianGrid vertical={false} stroke="var(--border)" />
							<XAxis
								dataKey="label"
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={{ stroke: "var(--border)" }}
							/>
							<YAxis
								tickFormatter={fmt.compact}
								width={48}
								tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
								tickLine={false}
								axisLine={false}
							/>
							<Tooltip cursor={{ fill: "var(--muted)" }} content={tip} />
							<Bar dataKey="totals.complaints" radius={[4, 4, 0, 0]} isAnimationActive={false}>
								{rows.map((r) => (
									<Cell key={r.value} fill={r.selected ? "var(--brand)" : "var(--chart-1)"} />
								))}
							</Bar>
						</BarChart>
					)}
				</ResponsiveContainer>
			</div>
		</ChartCard>
	);
}
