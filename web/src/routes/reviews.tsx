import { createFileRoute, Link } from "@tanstack/react-router";
import { NotYet } from "#/components/grumble/coming-soon";
import { ReviewTabs } from "#/components/grumble/review-tabs";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { modelName } from "#/lib/model-name";
import { citations, type Review, useReviews, weekLabel } from "#/lib/review-data";

export const Route = createFileRoute("/reviews")({
	head: () => ({
		meta: [
			{ title: "Weekly review · Grumble" },
			{
				name: "description",
				content:
					"What happened in Grumble each week: the daily runs, complaint counts and new enforcement actions, with every number checked.",
			},
		],
	}),
	component: ReviewsPage,
});

function ReviewsPage() {
	const state = useReviews();
	return (
		<Section>
			<PageHeader
				code="reviews"
				eyebrow="Weekly review"
				title="What happened each week"
				lead="A short summary of each week: how many complaints came in, what the CFPB did and whether Grumble's own daily runs worked."
				how="Code works out the facts and the scorecard, and an AI model on the project's own machine writes the sentences. Each number in them is checked against the facts it cites, and a review that fails is not published. Nobody reads a review before it is published, so a mistake found later is added as a correction."
			>
				<ReviewTabs />
			</PageHeader>
			<div className="mt-10">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{(state.status === "missing" || (state.status === "ready" && state.data.reviews.length === 0)) && (
					<NotYet>The first review arrives after the next daily run.</NotYet>
				)}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the reviews: {state.message}
					</p>
				)}
				{state.status === "ready" && state.data.reviews.length > 0 && (
					<ul className="grid gap-6" aria-label="Weekly reviews">
						{state.data.reviews.map((r) => (
							<ReviewCard key={r.week_start} review={r} />
						))}
					</ul>
				)}
			</div>
		</Section>
	);
}

function ReviewCard({ review }: { review: Review }) {
	const { text } = review;
	return (
		<li
			id={review.week_start}
			className="min-w-0 scroll-mt-24 rounded-3xl border bg-card p-6 shadow-sm md:p-8"
		>
			<h2 className="font-semibold text-muted-foreground text-sm">{weekLabel(review)}</h2>
			{text ? (
				<p className="mt-2 max-w-3xl text-balance font-medium text-2xl leading-snug tracking-tight">
					{text.headline.text} <Sources review={review} ids={text.headline.facts} />
				</p>
			) : (
				<p className="mt-2 max-w-3xl leading-relaxed">
					This week's written review was held back because it didn't pass its checks. The scorecard and facts
					below come from code.
				</p>
			)}
			{review.corrections.map((c) => (
				<p key={c.date + c.text} className="mt-4 max-w-3xl border-brand border-l-2 pl-4 leading-relaxed">
					<span className="font-semibold">Correction, {c.date}:</span> {c.text}
				</p>
			))}
			<dl className="mt-6 grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
				{review.scorecard.map((c) => (
					<div key={c.label} className="border-t pt-3">
						<dt className="text-muted-foreground text-sm">{c.label}</dt>
						<dd className="mt-1 font-medium text-lg tabular-nums">
							{c.value}
							{c.ok === false && <span className="ml-2 font-semibold text-brand text-sm">Needs a look</span>}
						</dd>
					</div>
				))}
			</dl>
			{text && (
				<div className="mt-8 grid gap-8 lg:grid-cols-2">
					<Sentences title="Also this week" review={review} sentences={text.points} />
					<Sentences title="To check next week" review={review} sentences={text.watch} />
				</div>
			)}
			<details className="mt-6" open={!text}>
				<summary className="cursor-pointer font-medium text-sm">The facts this comes from</summary>
				<ol className="mt-3 grid max-w-3xl list-decimal gap-2 pl-5 text-sm leading-relaxed">
					{review.facts.map((f) => (
						<li key={f.id}>
							{f.text}{" "}
							<a href={f.url} className="underline underline-offset-4">
								Source<span className="sr-only">: {f.text}</span>
							</a>
						</li>
					))}
				</ol>
			</details>
			<p className="mt-5 text-muted-foreground text-sm leading-relaxed">
				{text ? `Written by a local AI model (${modelName(review.model)}). ` : ""}A complaint is one person's
				account, not a finding about a company.{" "}
				<Link to="/quality" className="underline underline-offset-4">
					How the reviews score
				</Link>
			</p>
		</li>
	);
}

function Sentences({
	title,
	review,
	sentences,
}: {
	title: string;
	review: Review;
	sentences: { text: string; facts: string[] }[];
}) {
	return (
		<div>
			<h3 className="font-semibold">{title}</h3>
			<ul className="mt-3 grid gap-3">
				{sentences.map((s) => (
					<li key={s.text} className="leading-relaxed">
						{s.text} <Sources review={review} ids={s.facts} />
					</li>
				))}
			</ul>
		</div>
	);
}

function Sources({ review, ids }: { review: Review; ids: string[] }) {
	const cited = citations(review, ids);
	return (
		<span className="whitespace-nowrap font-normal text-muted-foreground text-sm tracking-normal">
			<span className="sr-only">From {cited.length === 1 ? "fact" : "facts"} </span>[{cited.join(", ")}]
		</span>
	);
}
