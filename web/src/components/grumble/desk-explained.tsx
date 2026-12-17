import type { ReactNode } from "react";
import { type Desk, useDesk } from "#/lib/desk-data";
import { fmt } from "#/lib/format";
import { REPO } from "#/lib/repo";
import { cn } from "#/lib/utils";

const link = "font-semibold text-brand underline-offset-4 hover:underline";

const STORY: { who: "AI" | "Person" | "Tests"; did: string; detail: ReactNode }[] = [
	{
		who: "AI",
		did: "Tried the site",
		detail: "Five AI reviewers each got a task on this site. One could use only a keyboard.",
	},
	{
		who: "AI",
		did: "Wrote up five problems",
		detail: "Each became a draft task, with the reviewers' words attached as evidence.",
	},
	{
		who: "Person",
		did: "Sent four back and rewrote one",
		detail: (
			<>
				Four were wrong: the fault was in the reviewers' tool, and the site was fine. The fifth was real, and{" "}
				<a href={`${REPO}/issues/149`} className={link}>
					became a task
				</a>{" "}
				after a rewrite with an AI assistant's help.
			</>
		),
	},
	{
		who: "Tests",
		did: "Checked the fix",
		detail: (
			<>
				The{" "}
				<a href={`${REPO}/pull/151`} className={link}>
					code change
				</a>{" "}
				had to pass the project's tests. It was released the same day.
			</>
		),
	},
];

/** A draft that really went over the desk, from the problem to the released fix. */
export function DeskStory() {
	return (
		<section className="mt-16" aria-labelledby="desk-story">
			<h2 id="desk-story" className="font-medium text-3xl tracking-tight">
				A real example, from problem to fix
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				This happened on 16 December 2026. The labels show who did each step.
			</p>
			<ol className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
				{STORY.map((s, n) => (
					<li
						key={s.did}
						className={cn(
							"rounded-2xl border bg-card p-5",
							s.who === "Person" && "border-brand/40 bg-brand/8",
						)}
					>
						<p className="flex items-center justify-between gap-3 text-[13px] text-muted-foreground">
							Step {n + 1}
							<span className="rounded-full border bg-background px-2.5 py-0.5 font-semibold text-foreground">
								{s.who}
							</span>
						</p>
						<h3 className="mt-3 font-semibold">{s.did}</h3>
						<p className="mt-1 text-muted-foreground text-sm leading-relaxed">{s.detail}</p>
					</li>
				))}
			</ol>
			<p className="mt-5 max-w-3xl leading-relaxed">
				You can see the result: press the Tab key at the top of any page here, and a “Skip to content” link
				appears. Without the person, four tasks for problems that don't exist would have been opened too.
			</p>
		</section>
	);
}

const POINTS = [
	{
		kind: "incident",
		when: "Something breaks",
		drafts:
			"The likely cause of a failed daily update, from its logs (the record a program keeps as it runs).",
		asks: "Do the logs really say that?",
	},
	{
		kind: "prd",
		when: "Deciding what to build",
		drafts:
			"A section of the requirements: what a new page is for, who needs it and how to tell if it worked.",
		asks: "Is this the right thing to build, and who says so?",
	},
	{
		kind: "issue",
		when: "Writing up a task",
		drafts: "A problem that reviewers or readers reported, written as a task. GitHub calls this an issue.",
		asks: "Is the problem real, and is it worth fixing?",
	},
	{
		kind: "change",
		when: "Changing the code",
		drafts: "A small code change for one task. The AI can't run it or put it on the site.",
		asks: "Does it do what the task asks, and nothing else?",
	},
] as const;

type Kind = Desk["kinds"][number];
const decided = (k: Kind) => k.approved + k.changed + k.sent_back;

function soFar(k: Kind | undefined): string {
	if (!k || decided(k) === 0) return "No decisions yet";
	const parts: [number, string][] = [
		[k.approved, "approved as written"],
		[k.changed, "changed first"],
		[k.sent_back, "sent back"],
	];
	return parts
		.filter(([n]) => n > 0)
		.map(([n, what]) => `${fmt.full(n)} ${what}`)
		.join(", ");
}

/** The four points in building the site where AI drafts and a person decides, with the real counts. */
export function DeskPoints() {
	const state = useDesk();
	const data = state.status === "ready" ? state.data : null; // the page makes sense without counts
	const kinds = POINTS.flatMap((p) => data?.kinds.find((k) => k.kind === p.kind) ?? []);
	const all = kinds.reduce((n, k) => n + decided(k), 0);
	const stepped = kinds.reduce((n, k) => n + k.changed + k.sent_back, 0);
	return (
		<section className="mt-16" aria-labelledby="desk-points">
			<h2 id="desk-points" className="font-medium text-3xl tracking-tight">
				Where AI helps manage the project
			</h2>
			<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
				Running a product means noticing problems, choosing what to build, writing tasks and checking the
				work. At each of these points AI writes the first draft, and a person makes the decision.
				{all > 0 &&
					` So far a person has changed or sent back ${fmt.full(stepped)} of ${fmt.full(all)} drafts, so the check matters.`}
			</p>
			<ul className="mt-6 grid gap-4 md:grid-cols-2">
				{POINTS.map((p) => (
					<li key={p.kind} className="rounded-2xl border bg-card p-5 md:p-6">
						<h3 className="font-semibold text-lg tracking-tight">{p.when}</h3>
						<dl className="mt-3 grid gap-3 text-sm leading-relaxed">
							<div>
								<dt className="text-[13px] text-muted-foreground">AI drafts</dt>
								<dd>{p.drafts}</dd>
							</div>
							<div>
								<dt className="text-[13px] text-muted-foreground">The person asks</dt>
								<dd>{p.asks}</dd>
							</div>
							{data && (
								<div>
									<dt className="text-[13px] text-muted-foreground">Decisions so far</dt>
									<dd className="font-semibold">{soFar(data.kinds.find((k) => k.kind === p.kind))}</dd>
								</div>
							)}
						</dl>
					</li>
				))}
			</ul>
		</section>
	);
}
