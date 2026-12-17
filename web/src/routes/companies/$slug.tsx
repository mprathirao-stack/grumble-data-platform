import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";
import { CompanyTimeline } from "#/components/grumble/company-timeline";
import { Eyebrow } from "#/components/site/eyebrow";
import { NotFound } from "#/components/site/not-found";
import { Section } from "#/components/site/section";
import { type Company, useCompany } from "#/lib/company-data";
import { fmt } from "#/lib/format";
import { useReveal } from "#/lib/motion";

export const Route = createFileRoute("/companies/$slug")({
	head: () => ({ meta: [{ title: "Company · Grumble" }] }),
	component: CompanyPage,
});

const money = (n: number | null) => (n === null ? "–" : `$${fmt.full(n)}`);

function CompanyPage() {
	useReveal();
	const { slug } = Route.useParams();
	const state = useCompany(slug);
	if (state.status === "missing") return <NotFound />;
	return (
		<Section>
			<Link
				to="/companies"
				className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground hover:text-foreground"
			>
				<ArrowLeft className="size-3.5" />
				All companies
			</Link>
			{state.status === "loading" && <p className="mt-8 text-muted-foreground">Loading…</p>}
			{state.status === "error" && (
				<p role="alert" className="mt-8 text-destructive">
					Couldn't load this company: {state.message}
				</p>
			)}
			{state.status === "ready" && <CompanyBody company={state.data} />}
		</Section>
	);
}

function CompanyBody({ company }: { company: Company }) {
	const last = company.months.at(-1);
	const responded = company.months.filter((m) => m.timely !== null);
	return (
		<>
			<title>{`${company.name} · Grumble`}</title>
			<div className="mt-6 max-w-3xl">
				<Eyebrow>Company</Eyebrow>
				<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
					{company.name}
				</h1>
				<p className="mt-5 text-lg text-muted-foreground leading-relaxed">
					{fmt.full(company.complaints)} complaints
					{last ? ` through ${fmt.date(last.month).replace(/ \d+,/, "")}` : ""} and {company.actions.length}{" "}
					enforcement {company.actions.length === 1 ? "action" : "actions"}.
					{company.other_names.length > 0 &&
						` Complaints filed under ${company.other_names.length === 1 ? "another name" : "other names"} are included: ${company.other_names.join("; ")}.`}
				</p>
			</div>
			{company.summary && (
				<section
					aria-labelledby="summary-heading"
					className="mt-8 max-w-3xl rounded-3xl border bg-card p-6 shadow-sm"
				>
					<h2 id="summary-heading" className="font-semibold text-base">
						Summary
					</h2>
					<p className="mt-2 text-base leading-relaxed">
						{company.summary.text} {company.summary.by_code}
					</p>
					<p className="mt-3 text-[13px] text-muted-foreground leading-relaxed">
						The sentences on complaint counts were written by a local AI model from this page's numbers
						through {company.summary.through}, and every number was checked before it was published.
						{company.summary.by_code && " The other sentences are filled in by code from the CFPB's records."}{" "}
						A complaint is one person's account, not a finding about the company.
					</p>
				</section>
			)}
			<div className="mt-10">
				<CompanyTimeline company={company} />
			</div>
			<div className="reveal mt-10 overflow-x-auto rounded-3xl border bg-card shadow-sm">
				<table className="w-full text-left text-sm tabular-nums">
					<caption className="px-5 pt-4 text-left font-semibold text-base">Enforcement actions</caption>
					<thead>
						<tr className="border-b">
							<th className="px-5 py-3 font-semibold">Filed</th>
							<th className="px-5 py-3 font-semibold">Action</th>
							<th className="px-5 py-3 font-semibold">CFPB status</th>
							<th className="px-5 py-3 text-right font-semibold">Civil penalty</th>
							<th className="px-5 py-3 text-right font-semibold">Redress</th>
						</tr>
					</thead>
					<tbody>
						{company.actions.map((a) => (
							<tr key={a.id} className="border-t">
								<td className="whitespace-nowrap px-5 py-2.5">{a.filed_on ? fmt.date(a.filed_on) : "–"}</td>
								<td className="px-5 py-2.5">
									<a href={a.url} className="underline-offset-4 hover:underline">
										{a.title}
									</a>
								</td>
								<td className="px-5 py-2.5">{a.status?.replaceAll("/", " / ") ?? "–"}</td>
								<td className="px-5 py-2.5 text-right">{money(a.civil_penalty_usd)}</td>
								<td className="px-5 py-2.5 text-right">{money(a.redress_usd)}</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
			<p className="mt-6 max-w-3xl text-[13px] text-muted-foreground leading-relaxed">
				Complaints are matched to actions by company name, so complaints filed under a name the match missed
				are not counted. Complaint counts show how many people complained. They are not a measure of a
				company's conduct.
				{company.actions.some((a) => a.several_parties) &&
					" Where an action names several parties, the amounts are for the whole action and may be shared or apply to another party."}
				{responded.length < company.months.length && " Months with no response yet show no on-time rate."}
			</p>
		</>
	);
}
