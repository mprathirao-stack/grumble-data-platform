import { createFileRoute } from "@tanstack/react-router";
import { NumbersTable } from "#/components/grumble/chart-bits";
import { NotYet } from "#/components/grumble/coming-soon";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { fmt } from "#/lib/format";
import { covered, type Pattern, type Patterns, recent, usePatterns } from "#/lib/pattern-data";

export const Route = createFileRoute("/complaints")({
	head: () => ({
		meta: [
			{ title: "What people complain about · Grumble" },
			{
				name: "description",
				content:
					"The most common kinds of complaint sent to the CFPB, in plain English, each with its count, its trend and an example.",
			},
		],
	}),
	component: ComplaintsPage,
});

const month = (iso = "") =>
	new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", {
		month: "short",
		year: "numeric",
		timeZone: "UTC",
	});

function ComplaintsPage() {
	const state = usePatterns();
	return (
		<Section>
			<PageHeader
				code="complaints"
				eyebrow="Complaints"
				title="What people complain about"
				lead="The subjects people complain about most often, in plain English, each with a made-up example or a CFPB action on a similar subject. People choose the subject from the CFPB's list when they complain, so each name below describes their view. A complaint is one person's account, not a finding about a company."
				how="The counts cover the last 12 full months. The newest months are left out because some of their complaints haven't been published yet, and the missing ones would look like a fall."
			/>
			<div className="mt-12">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{state.status === "missing" && <NotYet>The list arrives with the next daily run.</NotYet>}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the complaints: {state.message}
					</p>
				)}
				{state.status === "ready" && <Lists data={state.data} />}
			</div>
		</Section>
	);
}

function Lists({ data }: { data: Patterns }) {
	const { months, other, credit_reporting: credit } = data;
	const share = credit.complaints / (credit.complaints + other.complaints || 1);
	return (
		<>
			<div className="max-w-3xl rounded-3xl border bg-muted/40 p-6 text-sm leading-relaxed">
				<h2 className="font-semibold">About the examples</h2>
				<p className="mt-2">
					The CFPB no longer publishes what people wrote, so nothing here quotes a real complaint. A{" "}
					<strong>made-up example</strong> was written by a local AI model from the CFPB's label alone, and a
					person approved it. A <strong>CFPB action on a similar subject</strong> is a real case. Its text
					says what the CFPB found or alleged, and many companies settle without admitting it. It is not one
					of the complaints counted here. The company isn't named, because the case is there to show the
					subject. The link leads to the CFPB's page.
				</p>
			</div>
			<Part
				id="most-products"
				title="Banks, cards, loans and debt collection"
				intro={`${fmt.full(other.complaints)} complaints, ${month(months[0])} to ${month(months[months.length - 1])}. These ${other.patterns.length} kinds cover ${fmt.pct(covered(other))} of them. The list has the most common kind for each product, then the next most common overall.`}
				patterns={other.patterns}
				months={months}
			/>
			<Part
				id="credit-reporting"
				title="Credit reporting"
				intro={`${fmt.full(credit.complaints)} complaints, ${fmt.pct(share)} of all complaints in these months, so they have their own list. These ${credit.patterns.length} kinds cover ${fmt.pct(covered(credit))} of them.`}
				patterns={credit.patterns}
				months={months}
			/>
			<p className="mt-12 max-w-3xl text-muted-foreground text-sm leading-relaxed">
				A month is counted once it ended at least 21 days before the newest complaint, because recent
				complaints are still being published. "Ended in relief" means that the company closed the complaint
				with money or another remedy; complaints still in progress are left out. To file a complaint of your
				own, use{" "}
				<a
					className="text-brand underline underline-offset-4"
					href="https://www.consumerfinance.gov/complaint/"
				>
					the CFPB's complaint page
				</a>
				.
			</p>
		</>
	);
}

function Part({
	id,
	title,
	intro,
	patterns,
	months,
}: {
	id: string;
	title: string;
	intro: string;
	patterns: Pattern[];
	months: string[];
}) {
	return (
		<section id={id} aria-labelledby={`${id}-title`} className="mt-14 scroll-mt-24">
			<h2 id={`${id}-title`} className="font-medium text-3xl tracking-tight">
				{title}
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">{intro}</p>
			<ol className="mt-6 space-y-5">
				{patterns.map((p, i) => (
					<Card key={p.key} pattern={p} rank={i + 1} months={months} />
				))}
			</ol>
		</section>
	);
}

function Card({ pattern: p, rank, months }: { pattern: Pattern; rank: number; months: string[] }) {
	const label = [p.family, p.issue, p.sub_issue].filter(Boolean).join(" › ");
	return (
		<li id={p.key} className="min-w-0 scroll-mt-24 rounded-3xl border bg-card p-6 shadow-sm md:p-7">
			<div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_17rem] md:gap-10">
				<div className="min-w-0">
					<h3 className="font-medium text-xl tracking-tight">
						<span className="text-muted-foreground tabular-nums">{rank}.</span> {p.name}
					</h3>
					<p className="mt-1 text-[13px] text-muted-foreground">CFPB label: {label}</p>
					{p.example && (
						<div className="mt-5 border-chart-1 border-l-2 pl-4">
							<p className="font-semibold text-[13px]">Made-up example</p>
							<p className="mt-1 leading-relaxed">{p.example.text}</p>
						</div>
					)}
					{p.case && (
						<div className="mt-5 border-chart-2 border-l-2 pl-4">
							<p className="font-semibold text-[13px]">CFPB action on a similar subject</p>
							<p className="mt-1 leading-relaxed">{p.case.text}</p>
							<p className="mt-1 text-[13px] text-muted-foreground">
								<a className="text-brand underline underline-offset-4" href={p.case.url}>
									CFPB action{p.case.filed_on && ` filed ${fmt.date(p.case.filed_on)}`}
								</a>
								.{p.case.closed && " The CFPB now lists it as expired, terminated or dismissed."}
							</p>
						</div>
					)}
				</div>
				<div className="min-w-0">
					<p className="font-semibold text-3xl tabular-nums tracking-tight">{fmt.full(p.complaints)}</p>
					<p className="text-[13px] text-muted-foreground">complaints in 12 months</p>
					<Trend counts={p.by_month} months={months} />
					<p className="mt-2 text-[13px]">{recent(p.by_month)}.</p>
					{p.relief_share !== null && (
						<p className="mt-2 text-[13px]">
							<span className="font-semibold">{fmt.pct(p.relief_share)}</span> of closed complaints ended in
							relief.
						</p>
					)}
					<details className="mt-3 text-[13px]">
						<summary className="cursor-pointer text-muted-foreground hover:text-foreground">
							Show the numbers<span className="sr-only"> for {p.name}</span>
						</summary>
						<div className="mt-2 overflow-hidden rounded-xl border">
							<NumbersTable
								head={["Month", "Complaints"]}
								rows={months.map((m, i) => [month(m), fmt.full(p.by_month[i] ?? 0)])}
							/>
						</div>
					</details>
				</div>
			</div>
		</li>
	);
}

/** Complaints by month as a small area, from zero, with its first and last month named below. The
 * numbers are in the text and the table beside it, so the drawing is hidden from screen readers. */
function Trend({ counts, months }: { counts: number[]; months: string[] }) {
	const top = Math.max(...counts, 1);
	const step = 100 / Math.max(counts.length - 1, 1);
	const line = counts.map((n, i) => `${(i * step).toFixed(2)},${(38 - (36 * n) / top).toFixed(2)}`);
	return (
		<div className="mt-4" aria-hidden="true">
			<svg
				aria-hidden="true"
				viewBox="0 0 100 38"
				preserveAspectRatio="none"
				className="h-14 w-full text-chart-1"
			>
				<polygon points={`0,38 ${line.join(" ")} 100,38`} fill="currentColor" opacity={0.15} />
				<polyline
					points={line.join(" ")}
					fill="none"
					stroke="currentColor"
					strokeWidth={2}
					strokeLinejoin="round"
					vectorEffect="non-scaling-stroke"
				/>
			</svg>
			<div className="mt-1 flex justify-between border-t pt-1 text-[12px] text-muted-foreground">
				<span>{month(months[0])}</span>
				<span>{month(months[months.length - 1])}</span>
			</div>
		</div>
	);
}
