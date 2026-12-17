import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { NotYet } from "#/components/grumble/coming-soon";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { Input } from "#/components/ui/input";
import { useCompanies } from "#/lib/company-data";
import { fmt } from "#/lib/format";

export const Route = createFileRoute("/companies/")({
	head: () => ({
		meta: [
			{ title: "Companies · Grumble" },
			{
				name: "description",
				content:
					"Every company named in a CFPB enforcement action, with its complaints, timely responses and actions on one timeline.",
			},
		],
	}),
	component: CompaniesPage,
});

function CompaniesPage() {
	const state = useCompanies();
	const [query, setQuery] = useState("");
	const needle = query.trim().toLowerCase();
	return (
		<Section>
			<PageHeader
				code="companies"
				eyebrow="Companies"
				title="Companies named in enforcement actions"
				lead="The CFPB can take action against a company it believes has broken a consumer finance law, for example by filing a lawsuit or agreeing an order to pay customers back. Many companies settle without admitting what the CFPB said. Each company here has a page that shows its complaints over time beside the dates of those actions. A complaint is one person's account, not a finding about the company."
				how="Complaints and actions come from two separate sources with no shared ID, and companies are often spelled differently in each. Two names are matched if they differ only in capitals or endings such as Inc. A close match is used only after it has been reviewed."
			/>
			<div className="mt-10 max-w-md">
				<label htmlFor="company-filter" className="text-[13px] font-medium text-muted-foreground">
					Find a company
				</label>
				<Input
					id="company-filter"
					className="mt-2"
					placeholder="Bank, lender, servicer…"
					value={query}
					onChange={(e) => setQuery(e.target.value)}
				/>
			</div>
			<div className="mt-8">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{state.status === "missing" && <NotYet>Company pages arrive with the next daily run.</NotYet>}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the companies: {state.message}
					</p>
				)}
				{state.status === "ready" && (
					<CompanyTable
						rows={state.data.companies.filter((c) => !needle || c.name.toLowerCase().includes(needle))}
						total={state.data.companies.length}
					/>
				)}
			</div>
		</Section>
	);
}

function CompanyTable({
	rows,
	total,
}: {
	rows: { slug: string; name: string; complaints: number; actions: number; last_action: string | null }[];
	total: number;
}) {
	return (
		<div className="overflow-x-auto rounded-3xl border bg-card shadow-sm">
			<table className="w-full text-left text-sm tabular-nums">
				<caption className="px-5 pt-4 text-left text-[13px] text-muted-foreground">
					{rows.length === total ? `${total} companies` : `${rows.length} of ${total} companies`}, most
					complaints first
				</caption>
				<thead>
					<tr className="border-b">
						<th className="px-5 py-3 font-semibold">Company</th>
						<th className="px-5 py-3 text-right font-semibold">Complaints</th>
						<th className="px-5 py-3 text-right font-semibold">Actions</th>
						<th className="px-5 py-3 font-semibold">Latest action</th>
					</tr>
				</thead>
				<tbody>
					{rows.map((c) => (
						<tr key={c.slug} className="border-t">
							<td className="px-5 py-2.5">
								<Link
									to="/companies/$slug"
									params={{ slug: c.slug }}
									className="underline-offset-4 hover:underline"
								>
									{c.name}
								</Link>
							</td>
							<td className="px-5 py-2.5 text-right">{fmt.full(c.complaints)}</td>
							<td className="px-5 py-2.5 text-right">{c.actions}</td>
							<td className="px-5 py-2.5">{c.last_action ? fmt.date(c.last_action) : "–"}</td>
						</tr>
					))}
				</tbody>
			</table>
			{rows.length === 0 && <p className="px-5 pb-5 text-muted-foreground">No company matches that name.</p>}
		</div>
	);
}
