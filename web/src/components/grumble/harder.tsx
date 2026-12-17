import type { ReactNode } from "react";
import { GitHubIcon } from "#/components/site/github-icon";
import { fmt } from "#/lib/format";
import type { Journey } from "#/lib/journey-data";
import { type CODE, onGitHub } from "#/lib/repo";
import { cn } from "#/lib/utils";

type Harder = Journey["harder"];

/** The three transformations that take the most work, each with real records before and after. */
export function HarderTransformations({ harder: h }: { harder: Harder }) {
	if (!h.history && !h.matching && !h.amounts) return null;
	return (
		<section className="mt-20" aria-labelledby="harder">
			<h2 id="harder" className="font-medium text-3xl tracking-tight">
				The harder transformations
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				Fixing dates and empty cells is the simple part. These steps produce facts that no source states: what
				changed, which names mean the same company, and how much money an order involves.
			</p>
			<div className="mt-6 grid gap-6">
				{h.history && <RebuiltHistory history={h.history} />}
				{h.matching && <MatchedNames matching={h.matching} />}
				{h.amounts && <ReadAmounts amounts={h.amounts} />}
			</div>
		</section>
	);
}

function Transformation({
	id,
	title,
	why,
	before,
	after,
	result,
	code,
}: {
	id: string;
	title: string;
	why: string;
	before: { title: string; content: ReactNode };
	after: { title: string; content: ReactNode };
	result: string;
	code: keyof typeof CODE;
}) {
	return (
		<section aria-labelledby={id} className="rounded-3xl border bg-card p-6 md:p-8">
			<h3 id={id} className="font-semibold text-xl tracking-tight">
				{title}
			</h3>
			<p className="mt-2 max-w-3xl text-muted-foreground leading-relaxed">{why}</p>
			<div className="mt-5 grid gap-4 lg:grid-cols-2">
				{[before, after].map((side, i) => (
					<div key={side.title} className={cn("min-w-0 rounded-2xl border p-5", i === 1 && "bg-brand/8")}>
						<h4 className="font-semibold text-sm">{side.title}</h4>
						<div className="mt-3 text-sm">{side.content}</div>
					</div>
				))}
			</div>
			<p className="mt-5 max-w-3xl leading-relaxed">{result}</p>
			<a
				href={onGitHub(code)}
				className="mt-3 inline-flex items-center gap-1.5 font-semibold text-brand text-sm underline-offset-4 hover:underline"
			>
				<GitHubIcon className="size-4" />
				See the code on GitHub<span className="sr-only">: {title}</span>
			</a>
		</section>
	);
}

function RebuiltHistory({ history: h }: { history: NonNullable<Harder["history"]> }) {
	return (
		<Transformation
			id="harder-history"
			title="Rebuilding each complaint's history"
			why="The CFPB overwrites its file, so the file never says what changed or when. Grumble compares every saved copy with the one before it, complaint by complaint."
			before={{
				title: `Complaint ${h.complaint_id} in each saved copy`,
				content: (
					<dl className="divide-y">
						{h.in_copies.map((c) => (
							<div key={c.copy} className="flex flex-wrap justify-between gap-x-4 py-1.5">
								<dt className="text-muted-foreground">{fmt.date(c.copy)}</dt>
								<dd>{c.response ?? "Not in the file yet"}</dd>
							</div>
						))}
					</dl>
				),
			}}
			after={{
				title: "Its versions, with the copies each one covers",
				content: (
					<dl className="divide-y">
						{h.versions.map((v) => (
							<div key={v.seen_from} className="py-2">
								<dt className="font-semibold">{v.response ?? "No response yet"}</dt>
								<dd className="text-muted-foreground">
									First seen {fmt.date(v.seen_from)},{" "}
									{v.replaced_in ? `replaced by ${fmt.date(v.replaced_in)}` : "still current"}
								</dd>
							</div>
						))}
					</dl>
				),
			}}
			result={`In all, ${h.in_copies.length} copies with ${fmt.full(h.rows_compared)} rows became ${fmt.full(h.versions_total)} dated versions. Comparing them found ${fmt.full(h.changed)} changes and ${fmt.full(h.removed)} removals. A date is when a copy first showed the change, so the change itself may have come earlier.`}
			code="changes"
		/>
	);
}

const OUTCOMES = {
	same: "Same company: the simplified names are identical",
	accepted: "Same company, after review",
	rejected: "Different companies, after review",
} as const;

function MatchedNames({ matching: m }: { matching: NonNullable<Harder["matching"]> }) {
	return (
		<Transformation
			id="harder-matching"
			title="Matching company names across sources"
			why="Legal actions and complaints share no company ID, only names, and the names are written differently. A wrong match would attach one company's complaints or actions to another, so a close match is never accepted by rule alone."
			before={{
				title: "The names in the two sources",
				content: (
					<ul className="divide-y">
						{m.pairs.map((p) => (
							<li key={p.outcome} className="py-2.5">
								<p>
									<span className="text-muted-foreground">Legal action: </span>
									{p.party}
								</p>
								<p className="mt-0.5 break-words">
									<span className="text-muted-foreground">Complaints: </span>
									{p.company}
								</p>
							</li>
						))}
					</ul>
				),
			}}
			after={{
				title: "The decision on each pair",
				content: (
					<ul className="divide-y">
						{m.pairs.map((p) => (
							<li key={p.outcome} className="py-2.5">
								<p className="font-semibold">{OUTCOMES[p.outcome]}</p>
								<p className="mt-0.5 break-words text-muted-foreground">
									{p.outcome === "same"
										? `Both simplify to “${p.party_key}”`
										: `${p.party}: ${p.note ?? "no note"}`}
								</p>
							</li>
						))}
					</ul>
				),
			}}
			result={`Of the pairs considered, ${fmt.full(m.same)} were accepted because the simplified names are identical, ${fmt.full(m.accepted)} were accepted after review and ${fmt.full(m.rejected)} were rejected. That links ${fmt.full(m.linked)} of ${fmt.full(m.actions)} legal actions to companies people complained about.`}
			code="companies"
		/>
	);
}

const KINDS = {
	civil_penalty: "Civil penalty (a fine)",
	redress: "Redress (money for customers)",
	disgorgement: "Disgorgement (profits given up)",
	other: "Other amount",
} as const;

function ReadAmounts({ amounts: a }: { amounts: NonNullable<Harder["amounts"]> }) {
	return (
		<Transformation
			id="harder-amounts"
			title="Reading money out of legal text"
			why="The CFPB describes its legal actions in sentences, with no table of amounts. The words around each figure say what it is for, and whether it was suspended, which means ordered but not expected to be paid."
			before={{
				title: "A sentence from the CFPB's page",
				content: (
					<>
						<blockquote className="border-l-2 pl-4 leading-relaxed">{a.sentence}</blockquote>
						<p className="mt-3 text-muted-foreground">
							From{" "}
							<a href={a.url} className="underline underline-offset-4">
								{a.action}
							</a>
						</p>
					</>
				),
			}}
			after={{
				title: "The amounts read from it",
				content: (
					<dl className="divide-y">
						{a.read.map((x) => (
							<div key={`${x.kind}|${x.usd}`} className="py-2">
								<dt>{KINDS[x.kind]}</dt>
								<dd>
									<span className="font-semibold tabular-nums">${fmt.full(x.usd)}</span>{" "}
									<span className="text-muted-foreground">
										{x.suspended ? "suspended, so left out of the totals" : "counted in the totals"}
									</span>
								</dd>
							</div>
						))}
					</dl>
				),
			}}
			result={`The same rules read ${fmt.full(a.found)} amounts from the pages of ${fmt.full(a.actions)} actions: ${fmt.full(a.penalties)} penalties, ${fmt.full(a.redress)} amounts for customers and other figures, such as a company's assets. ${fmt.full(a.suspended)} are marked as suspended. Each amount keeps its sentence, so it can be checked.`}
			code="amounts"
		/>
	);
}
