import { createFileRoute } from "@tanstack/react-router";
import { NotYet } from "#/components/grumble/coming-soon";
import { LocalModels } from "#/components/grumble/local-models";
import { ReviewTabs } from "#/components/grumble/review-tabs";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { useDesk } from "#/lib/desk-data";
import { modelName } from "#/lib/model-name";
import {
	type Feature,
	GROUP_LABELS,
	type Quality,
	scoreRows,
	scoreText,
	useQuality,
} from "#/lib/quality-data";

export const Route = createFileRoute("/quality")({
	head: () => ({
		meta: [
			{ title: "AI quality · Grumble" },
			{
				name: "description",
				content:
					"Test scores for every job AI does in Grumble, with every run and examples of what it got wrong.",
			},
		],
	}),
	component: QualityPage,
});

function QualityPage() {
	const state = useQuality();
	return (
		<Section>
			<PageHeader
				code="quality"
				eyebrow="AI quality"
				title="How well the AI does each job"
				lead="Grumble gives AI models on its own machine several jobs, such as writing the weekly review and pulling penalties out of legal orders. AI makes mistakes, so this page shows how each job was tested, every score and real examples of what went wrong. Jobs without a test are listed at the end."
				how="The AI's answers are compared with known right answers. A practice test is used while the AI's instructions are being improved. A held-out test is kept aside until that work is done, so it shows how the AI does on questions nobody tuned it for. It is the fairer score and comes first."
			>
				<ReviewTabs />
			</PageHeader>
			<div className="mt-10">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{state.status === "missing" && <NotYet>The scores arrive with the next daily run.</NotYet>}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the scores: {state.message}
					</p>
				)}
				{state.status === "ready" && <Scores quality={state.data} />}
			</div>
		</Section>
	);
}

function Scores({ quality }: { quality: Quality }) {
	return (
		<>
			<LocalModels />
			<div className="mb-8 max-w-3xl">
				<h2 className="font-medium text-2xl tracking-tight">How to read the scores</h2>
				<p className="mt-3 text-muted-foreground leading-relaxed">
					“7 of 9” means 7 right answers out of 9. Each column is one time the test was run, newest first, and
					“instructions v2” is the second version of what the AI was told to do. The smaller “likely” range
					shows where the true score probably lies. It is wide when the test has few questions.
				</p>
			</div>
			<ul className="grid gap-6" aria-label="Jobs the AI does">
				{quality.features.map((f) => (
					<FeatureCard key={f.id} feature={f} />
				))}
			</ul>
			{quality.not_scored.length > 0 && (
				<div className="mt-12 max-w-3xl">
					<h2 className="font-medium text-2xl tracking-tight">Not scored</h2>
					<ul className="mt-4 grid gap-3">
						{quality.not_scored.map((n) => (
							<li key={n.name}>
								<span className="font-semibold">{n.name}.</span>{" "}
								<span className="text-muted-foreground">{n.reason}</span>
							</li>
						))}
					</ul>
				</div>
			)}
			<Decisions />
		</>
	);
}

/** What a person decided about the drafts that would lead to an action (#129): totals only. */
function Decisions() {
	const state = useDesk();
	if (state.status !== "ready") return null;
	const ai = state.data.ai_reviewers;
	return (
		<div className="mt-12">
			<h2 className="font-medium text-2xl tracking-tight">Drafts a person decides on</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				Drafts that would open a task, set a target or change code wait for a person. Incident drafts are
				shown on the status page first, and a person checks them afterwards.
			</p>
			{/* biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling table needs keyboard access */}
			<section className="mt-5 overflow-x-auto" aria-label="Decisions on drafts" tabIndex={0}>
				<table className="w-full max-w-3xl text-left text-sm">
					<thead>
						<tr className="border-b">
							{["Kind", "Waiting", "Approved", "Approved with changes", "Sent back"].map((h) => (
								<th key={h} className="py-2 pr-4 font-semibold">
									{h}
								</th>
							))}
						</tr>
					</thead>
					<tbody>
						{state.data.kinds.map((k) => (
							<tr key={k.kind} className="border-t">
								<th scope="row" className="min-w-44 py-2 pr-4 font-normal">
									{k.label}
								</th>
								<td className="py-2 pr-4 tabular-nums">{k.waiting}</td>
								<td className="py-2 pr-4 tabular-nums">{k.approved}</td>
								<td className="py-2 pr-4 tabular-nums">{k.changed}</td>
								<td className="py-2 pr-4 tabular-nums">{k.sent_back}</td>
							</tr>
						))}
					</tbody>
				</table>
			</section>
			{ai && ai.waiting + ai.accepted + ai.rejected + ai.wrong > 0 && (
				<p className="mt-5 max-w-3xl leading-relaxed">
					<span className="font-semibold">AI reviewers.</span> AI models try tasks on this site and report
					what got in their way. A person accepted {ai.accepted} of their findings, rejected {ai.rejected} and
					found {ai.wrong} to be wrong. {ai.waiting} are waiting. None of these count as feedback from people.
				</p>
			)}
		</div>
	);
}

function FeatureCard({ feature }: { feature: Feature }) {
	const rows = scoreRows(feature);
	return (
		<li id={feature.id} className="min-w-0 scroll-mt-24 rounded-3xl border bg-card p-6 shadow-sm">
			<h2 className="font-medium text-2xl tracking-tight">{feature.name}</h2>
			<p className="mt-2 max-w-3xl leading-relaxed">{feature.what}</p>
			<p className="mt-2 max-w-3xl text-muted-foreground text-sm leading-relaxed">
				Tested on {feature.test_set} AI model, run locally: {modelName(feature.model)}.
			</p>
			{/* biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling table needs keyboard access */}
			<section className="mt-5 overflow-x-auto" aria-label={`${feature.name}: scores`} tabIndex={0}>
				<table className="w-full text-left text-sm">
					<thead>
						<tr className="border-b align-bottom">
							<th className="py-2 pr-4 font-semibold">Measure</th>
							{feature.runs.map((r) => (
								<th key={r.label} className="py-2 pr-4 font-semibold">
									{r.label}
								</th>
							))}
						</tr>
					</thead>
					<tbody>
						{rows.map((row) => (
							<tr key={`${row.group}|${row.measure}`} className="border-t align-top">
								<th scope="row" className="min-w-44 py-2 pr-4 font-normal">
									{row.measure}
									<span className="block text-muted-foreground text-xs">{GROUP_LABELS[row.group]}</span>
								</th>
								{feature.runs.map((r, i) => {
									const c = row.cells[i];
									return (
										<td key={r.label} className="whitespace-nowrap py-2 pr-4 tabular-nums">
											{c ? scoreText(c) : <span className="text-muted-foreground">Not tested</span>}
											{c && c.low !== null && c.high !== null && (
												<span className="block text-muted-foreground text-xs">
													likely {Math.round(c.low * 100)}% to {Math.round(c.high * 100)}%
												</span>
											)}
										</td>
									);
								})}
							</tr>
						))}
					</tbody>
				</table>
			</section>
			<p className="mt-4 max-w-3xl text-muted-foreground text-sm leading-relaxed">{feature.caution}</p>
			{feature.failures.length === 0 ? (
				<p className="mt-4 text-sm">The last run had no wrong answers to show.</p>
			) : (
				<details className="mt-4">
					<summary className="cursor-pointer font-medium text-sm">
						What it got wrong ({feature.failures.length} of {feature.failures_total} shown)
					</summary>
					<ul className="mt-3 grid gap-4" aria-label={`${feature.name}: wrong answers`}>
						{feature.failures.map((m) => (
							<li key={m.input} className="max-w-3xl border-l-2 pl-4 text-sm leading-relaxed">
								<p className="font-medium">{m.input}</p>
								<p className="break-words">Got: {m.got}</p>
								<p className="break-words text-muted-foreground">Expected: {m.expected}</p>
							</li>
						))}
					</ul>
				</details>
			)}
			<a href={feature.doc} className="mt-5 inline-block font-medium text-sm underline underline-offset-4">
				How it works and how it is tested<span className="sr-only">: {feature.name}</span>
			</a>
		</li>
	);
}
