import { createFileRoute, Link } from "@tanstack/react-router";
import { type ReactNode, useState } from "react";
import { NotYet } from "#/components/grumble/coming-soon";
import { DataTabs } from "#/components/grumble/data-tabs";
import { HarderTransformations } from "#/components/grumble/harder";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { fmt } from "#/lib/format";
import { type Journey, type JourneyExample, reshaped, useJourney } from "#/lib/journey-data";
import { tidyName } from "#/lib/names";
import { onGitHub } from "#/lib/repo";
import { cn } from "#/lib/utils";

export const Route = createFileRoute("/journey")({
	head: () => ({
		meta: [
			{ title: "From raw to finished · Grumble" },
			{
				name: "description",
				content:
					"Real complaints followed from the CFPB's original file to the numbers on this site, with every change made on the way.",
			},
		],
	}),
	component: JourneyPage,
});

function JourneyPage() {
	const state = useJourney();
	return (
		<Section>
			<PageHeader
				code="journey"
				eyebrow="Data"
				title="From raw to finished"
				lead="The CFPB publishes its complaints as plain text: no real dates, two facts in one cell, names that change over the years. This page follows real complaints from that file to the numbers on this site, and shows every change made on the way."
				how="The original values are kept untouched beside the cleaned ones, so any result can be traced back to what the CFPB published. The cleaning rules are written in SQL and run the same way on every row, every day."
			>
				<DataTabs />
			</PageHeader>
			<div className="mt-12">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{state.status === "missing" && <NotYet>The examples arrive with the next daily run.</NotYet>}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the examples: {state.message}
					</p>
				)}
				{state.status === "ready" && <Ready data={state.data} />}
			</div>
		</Section>
	);
}

function Ready({ data }: { data: Journey }) {
	const [key, setKey] = useState(data.examples[0]?.key);
	const example = data.examples.find((e) => e.key === key);
	return (
		<>
			{example && (
				<>
					<fieldset>
						<legend className="font-semibold">Choose a complaint to follow</legend>
						<div className="mt-3 flex flex-wrap gap-2">
							{data.examples.map((e) => (
								<label
									key={e.key}
									className="cursor-pointer rounded-full border bg-card px-4 py-2 font-medium text-sm hover:bg-muted has-checked:border-foreground has-checked:bg-foreground has-checked:text-background has-focus-visible:ring-2 has-focus-visible:ring-brand has-focus-visible:ring-offset-2"
								>
									<input
										type="radio"
										name="example"
										className="sr-only"
										checked={e.key === key}
										onChange={() => setKey(e.key)}
									/>
									{e.title}
								</label>
							))}
						</div>
					</fieldset>
					<p className="mt-4 max-w-3xl leading-relaxed" aria-live="polite">
						{example.why}{" "}
						<span className="text-muted-foreground">
							Complaint {example.complaint_id}. A complaint is one person's account, not a finding about the
							company.
						</span>
					</p>
					<Steps example={example} data={data} />
				</>
			)}
			<WholeFile totals={data.totals} />
			<HarderTransformations harder={data.harder} />
			<Sources sources={data.sources} />
		</>
	);
}

function Steps({ example: e, data }: { example: JourneyExample; data: Journey }) {
	return (
		<ol className="mt-10 grid gap-12">
			<Step
				n={1}
				title="As the CFPB published it"
				text={`This is one line of the CFPB's file of ${fmt.date(e.copy)}: ${data.fields.length} values with commas between them, all of them plain text. Two commas in a row mean an empty cell. Grumble first stores these values unchanged, in the layer called bronze.`}
			>
				<section aria-label="The original line" className="rounded-2xl border bg-card p-5">
					<p className="text-[13px] text-muted-foreground">The file's first line names the columns</p>
					<p className="mt-1 break-words font-mono text-[13px] text-muted-foreground leading-relaxed">
						{data.fields.map((f) => f.name).join(",")}
					</p>
					<p className="mt-4 text-[13px] text-muted-foreground">This complaint's line</p>
					<p className="mt-1 break-words font-mono text-[13px] leading-relaxed">{e.line}</p>
				</section>
			</Step>
			{e.cleaned ? (
				<Step
					n={2}
					title="After cleaning"
					text="The same complaint, value by value, in the layer called silver. Cleaning changed the values in the shaded rows."
					link={
						<a href={onGitHub("cleaning")} className="underline underline-offset-4">
							Read the cleaning code
						</a>
					}
				>
					<Cleaned example={e} cleaned={e.cleaned} fields={data.fields} />
				</Step>
			) : (
				<Step
					n={2}
					title="Not in the cleaned table"
					text={`The CFPB's newest file no longer has this complaint, so it has no row in the cleaned table and no chart counts it. It was last in the file of ${fmt.date(e.last_seen)}. The public data doesn't say why it was removed.`}
				/>
			)}
			{e.counted && (
				<Step
					n={3}
					title="Grouped and counted"
					text="The cleaned complaint is linked to a list of companies and a list of products, then counted with the others like it. This layer is called gold, and the charts read their numbers from it."
				>
					<Counted counted={e.counted} product={e.raw[1] ?? null} />
				</Step>
			)}
			<Step
				n={e.counted ? 4 : 3}
				title="How it changed between copies"
				text="Grumble compares each saved copy of the file with the one before. When a complaint changes, the old version is kept with the date the new one was first seen."
			>
				<History example={e} />
			</Step>
		</ol>
	);
}

function Step({
	n,
	title,
	text,
	link,
	children,
}: {
	n: number;
	title: string;
	text: string;
	link?: ReactNode;
	children?: ReactNode;
}) {
	return (
		<li className="min-w-0">
			<h2 className="flex items-center gap-3 font-medium text-2xl tracking-tight">
				<span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-brand font-semibold text-brand-foreground text-sm">
					{n}
				</span>
				{title}
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				{text} {link}
			</p>
			{children && <div className="mt-5">{children}</div>}
		</li>
	);
}

const Missing = ({ children }: { children: string }) => (
	<span className="text-muted-foreground italic">{children}</span>
);

function Cleaned({
	example,
	cleaned,
	fields,
}: {
	example: JourneyExample;
	cleaned: NonNullable<JourneyExample["cleaned"]>;
	fields: Journey["fields"];
}) {
	return (
		<section aria-label="Each value before and after cleaning" className="rounded-2xl border bg-card">
			<table className="w-full text-left text-sm max-md:block">
				<thead className="max-md:sr-only">
					<tr className="border-b">
						<th className="w-[36%] px-5 py-3 font-semibold">Column and what happens to it</th>
						<th className="w-[26%] px-5 py-3 font-semibold">As published</th>
						<th className="px-5 py-3 font-semibold">After cleaning</th>
					</tr>
				</thead>
				<tbody className="max-md:block">
					{fields.map((f, i) => {
						const raw = example.raw[i] ?? null;
						const after = cleaned[i] ?? [];
						const changed = reshaped(raw, after);
						return (
							<tr
								key={f.name}
								className={cn(
									"border-t align-top max-md:block max-md:px-5 max-md:py-4",
									changed && "bg-brand/8",
								)}
							>
								<th scope="row" className="font-normal max-md:block md:px-5 md:py-3">
									<span className="font-semibold">{f.name}</span>
									{changed && <span className="sr-only"> (changed)</span>}
									<span className="mt-0.5 block text-[13px] text-muted-foreground leading-snug">
										{f.rule}
									</span>
								</th>
								<td className="break-words font-mono text-[13px] max-md:mt-3 max-md:block md:px-5 md:py-3">
									<span
										className="block font-sans text-[12px] text-muted-foreground md:hidden"
										aria-hidden="true"
									>
										As published
									</span>
									{raw ?? <Missing>empty</Missing>}
								</td>
								<td className="break-words max-md:mt-3 max-md:block md:px-5 md:py-3">
									<dl className="grid gap-1.5">
										{after.map((c) => (
											<div key={c.column}>
												<dt className="text-[12px] text-muted-foreground">{c.column}</dt>
												<dd className="font-mono text-[13px]">{c.value ?? <Missing>missing</Missing>}</dd>
											</div>
										))}
									</dl>
								</td>
							</tr>
						);
					})}
				</tbody>
			</table>
		</section>
	);
}

function Counted({
	counted: c,
	product,
}: {
	counted: NonNullable<JourneyExample["counted"]>;
	product: string | null;
}) {
	const month = new Date(`${c.month}T00:00:00Z`).toLocaleDateString("en-US", {
		month: "long",
		year: "numeric",
		timeZone: "UTC",
	});
	return (
		<dl className="grid gap-5 md:grid-cols-3">
			<Card term="Product group" value={c.product_family}>
				{product === c.product_family
					? "The CFPB's own name for the product is also the name of its group."
					: `The CFPB called it “${product}”. The group holds every name the CFPB has used for this kind of product.`}
			</Card>
			<Card term="Company" value={tidyName(c.company_name)}>
				{c.is_credit_bureau
					? "One of the three credit bureaus, which are counted apart from everyone else."
					: "Not one of the three credit bureaus, so it is counted with all other companies."}
			</Card>
			<Card term="Counted in" value={`1 of ${fmt.full(c.complaints)}`}>
				{`complaints in the group “${c.product_family}” in ${month}, counting ${c.is_credit_bureau ? "only the credit bureaus" : "every company except the credit bureaus"}. Of those, ${fmt.full(c.timely)} were answered on time and ${fmt.full(c.closed_with_relief)} ended in relief, such as money back or a corrected record.`}
			</Card>
		</dl>
	);
}

function Card({ term, value, children }: { term: string; value: string; children: ReactNode }) {
	return (
		<div className="rounded-2xl border bg-card p-5">
			<dt className="text-[13px] text-muted-foreground">{term}</dt>
			<dd className="mt-1 text-balance font-semibold text-xl tracking-tight">{value}</dd>
			<dd className="mt-2 text-[13px] text-muted-foreground leading-relaxed">{children}</dd>
		</div>
	);
}

function History({ example: e }: { example: JourneyExample }) {
	return (
		<ol className="grid gap-3 md:grid-cols-3">
			{e.history.map((h, i) => (
				<li key={h.seen_from} className="rounded-2xl border bg-card p-5">
					<p className="text-[13px] text-muted-foreground">
						{i === 0 ? "First seen in the copy of " : "Changed by the copy of "}
						{fmt.date(h.seen_from)}
					</p>
					<p className="mt-1 font-semibold">{h.company_response ?? "No response yet"}</p>
					<p className="mt-1 text-[13px] text-muted-foreground">
						Answered on time: {h.is_timely === null ? "not given" : h.is_timely ? "yes" : "no"}
					</p>
				</li>
			))}
			<li className="rounded-2xl border border-dashed p-5 text-[13px] text-muted-foreground leading-relaxed">
				{e.removed
					? `Gone from every copy after ${fmt.date(e.last_seen)}.`
					: e.history.length === 1
						? `No change in any copy since, up to ${fmt.date(e.last_seen)}.`
						: `Still the same in the copy of ${fmt.date(e.last_seen)}.`}
			</li>
		</ol>
	);
}

function WholeFile({ totals: t }: { totals: Journey["totals"] }) {
	const stages: [string, string, string][] = [
		[
			"Saved copies of the file",
			fmt.full(t.copies),
			"Daily copies, and older ones from the Internet Archive",
		],
		["Cleaned complaints", fmt.full(t.complaints), "One row for each complaint in the newest copy"],
		[
			"Versions of complaints",
			fmt.full(t.versions),
			"Each complaint as first seen, and again each time it changed",
		],
		["Company names", fmt.full(t.companies), "One row for each name as published"],
		["Product groups", fmt.full(t.product_groups), `From the ${t.product_names} names the CFPB has used`],
		[
			"Monthly totals",
			fmt.full(t.monthly_rows),
			"By month and product group, with the credit bureaus counted apart, for the charts to load",
		],
	];
	const rules: [string, number][] = [
		["Complaints with a tag split into yes or no", t.tagged],
		["Complaints with a shortened ZIP code", t.short_zip],
		["Complaints without any usable ZIP code", t.no_zip],
		["Complaints with no sub-issue, marked as missing", t.no_sub_issue],
	];
	return (
		<section className="mt-20" aria-labelledby="whole-file">
			<h2 id="whole-file" className="font-medium text-3xl tracking-tight">
				The same steps for the whole file
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				The rules above run on every complaint. Millions of rows become a monthly summary small enough for a
				web page to load in a moment. The detailed tables are kept as well.
			</p>
			<dl className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
				{stages.map(([name, value, note]) => (
					<Card key={name} term={name} value={value}>
						{note}
					</Card>
				))}
			</dl>
			<h3 className="mt-10 font-semibold text-lg tracking-tight">How often the rules applied</h3>
			<dl className="mt-3 max-w-3xl divide-y border-y text-sm">
				{rules.map(([name, n]) => (
					<div key={name} className="flex flex-wrap justify-between gap-x-6 gap-y-1 py-3">
						<dt>{name}</dt>
						<dd className="text-muted-foreground tabular-nums">
							{fmt.full(n)}
							{t.complaints > 0 && ` (${fmt.pct(n / t.complaints)})`}
						</dd>
					</div>
				))}
			</dl>
		</section>
	);
}

function Sources({ sources }: { sources: Journey["sources"] }) {
	if (sources.length === 0) return null;
	return (
		<section className="mt-20" aria-labelledby="sources">
			<h2 id="sources" className="font-medium text-3xl tracking-tight">
				The other sources
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				Complaints alone can't say which state or bank gets many for its size, or what actions the CFPB has
				taken. The sources below fill those gaps and help check the main file. Each arrives in its own form,
				so one real record from each is shown before and after cleaning.
			</p>
			<ul className="mt-6 grid gap-5 lg:grid-cols-2">
				{sources.map((s) => (
					<li key={s.name} className="min-w-0 rounded-3xl border bg-card p-6">
						<h3 className="font-semibold text-lg tracking-tight">{s.name}</h3>
						<p className="mt-1 text-muted-foreground text-sm leading-relaxed">
							{s.what} {fmt.full(s.rows)} records.
						</p>
						<div className="mt-4 grid gap-4 sm:grid-cols-2">
							<Cells title="As published" cells={s.before} />
							<Cells title="After cleaning" cells={s.after} tinted />
						</div>
						<p className="mt-4 text-sm">
							<span className="font-semibold">Used for: </span>
							<span className="text-muted-foreground">{s.use}</span>
						</p>
					</li>
				))}
			</ul>
			<p className="mt-10">
				<Link to="/tables" className="font-semibold text-brand underline-offset-4 hover:underline">
					Download the finished tables
				</Link>{" "}
				or{" "}
				<Link to="/sql" className="font-semibold text-brand underline-offset-4 hover:underline">
					query them with SQL
				</Link>
				.
			</p>
		</section>
	);
}

function Cells({
	title,
	cells,
	tinted,
}: {
	title: string;
	cells: { name: string; value: string | null }[];
	tinted?: boolean;
}) {
	return (
		<div className={cn("min-w-0 rounded-2xl border p-4", tinted && "bg-brand/8")}>
			<p className="font-semibold text-[13px]">{title}</p>
			<dl className="mt-2 grid gap-2">
				{cells.map((c) => (
					<div key={c.name}>
						<dt className="text-[12px] text-muted-foreground">{c.name}</dt>
						<dd className="break-words font-mono text-[13px]">{c.value ?? <Missing>missing</Missing>}</dd>
					</div>
				))}
			</dl>
		</div>
	);
}
