import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { ApprovalDesk } from "#/components/grumble/desk";
import { DeskPoints, DeskStory } from "#/components/grumble/desk-explained";
import { ReviewTabs } from "#/components/grumble/review-tabs";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { Button } from "#/components/ui/button";
import { EXAMPLE_GUIDES, exampleDesk } from "#/lib/desk";

export const Route = createFileRoute("/desk")({
	head: () => ({
		meta: [
			{ title: "Approval desk · Grumble" },
			{
				name: "description",
				content:
					"How AI helps run this project, and how a person checks its drafts before anything is done with them.",
			},
		],
	}),
	component: DeskPage,
});

const CHOICES = [
	{ name: "Approve", what: "The draft matches its evidence and is worth doing." },
	{ name: "Edit", what: "The idea is right but the draft isn't. Correct it and say why." },
	{ name: "Send back", what: "It is wrong, or you don't want it. Give a reason." },
];

function DeskPage() {
	// made in the browser: the decisions live in its storage
	const [desk, setDesk] = useState<ReturnType<typeof exampleDesk> | null>(null);
	const [round, setRound] = useState(0);
	useEffect(() => setDesk(exampleDesk(window.localStorage)), []);
	return (
		<Section>
			<PageHeader
				code="desk"
				eyebrow="Approval desk"
				title="How a person checks the AI's drafts"
				lead="AI can write something that sounds right and is wrong. AI models help run this project: they explain failures, suggest what to build, write up tasks and propose code. When a draft would lead to an action, it waits on the approval desk until a person has compared it with its evidence and decided."
				how="This way of working is often called “human in the loop”. The drafts come from AI models on the project's own machine. Each draft names its evidence, and code checks it before anyone sees it. An approval covers only the exact text that was approved, so a later edit needs a new decision."
			>
				<ReviewTabs />
			</PageHeader>
			<DeskStory />
			<DeskPoints />
			<section className="mt-16" aria-labelledby="desk-try">
				<h2 id="desk-try" className="font-medium text-3xl tracking-tight">
					Try the desk yourself
				</h2>
				<p className="mt-3 max-w-3xl text-muted-foreground leading-relaxed">
					This is a working copy of the real desk with four made-up drafts, one for each point above. Some of
					them don't match their evidence. Read a draft, compare it with the evidence under it, then choose:
				</p>
				<dl className="mt-5 mb-10 grid gap-4 sm:grid-cols-3">
					{CHOICES.map((c) => (
						<div key={c.name} className="rounded-2xl border bg-card p-5">
							<dt className="font-semibold">{c.name}</dt>
							<dd className="mt-1 text-muted-foreground text-sm">{c.what}</dd>
						</div>
					))}
				</dl>
				{desk ? (
					<ApprovalDesk key={round} source={desk} guides={EXAMPLE_GUIDES} />
				) : (
					<p className="text-muted-foreground">Loading…</p>
				)}
			</section>
			<div className="mt-10 flex max-w-3xl flex-wrap items-center gap-4">
				<p className="text-muted-foreground text-sm">
					Your decisions stay in this browser. Nothing is sent, and no issue or pull request is opened. The
					maintainer uses the same page with the real drafts, on a private machine and behind a password.
				</p>
				<Button
					variant="outline"
					size="sm"
					onClick={() => {
						desk?.reset();
						setRound((n) => n + 1);
					}}
				>
					Start the examples again
				</Button>
			</div>
		</Section>
	);
}
