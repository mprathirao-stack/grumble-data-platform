import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { ApprovalDesk } from "#/components/grumble/desk";
import { ReviewTabs } from "#/components/grumble/review-tabs";
import { Eyebrow } from "#/components/site/eyebrow";
import { Section } from "#/components/site/section";
import { Button } from "#/components/ui/button";
import { exampleDesk } from "#/lib/desk";

export const Route = createFileRoute("/desk")({
	head: () => ({
		meta: [
			{ title: "Approval desk · Grumble" },
			{
				name: "description",
				content: "Try the step where a person checks an AI draft before anything is done with it.",
			},
		],
	}),
	component: DeskPage,
});

const STEPS = [
	{ name: "A model writes a draft", what: "It gets a fixed set of evidence and says what it used." },
	{ name: "Code checks it", what: "A draft that fails the checks never reaches the desk." },
	{ name: "A person decides", what: "They approve it, fix it or send it back with a reason." },
	{ name: "The approved text is used", what: "If the wording changes later, it needs a new decision." },
];

function DeskPage() {
	// made in the browser: the decisions live in its storage
	const [desk, setDesk] = useState<ReturnType<typeof exampleDesk> | null>(null);
	const [round, setRound] = useState(0);
	useEffect(() => setDesk(exampleDesk(window.localStorage)), []);
	return (
		<Section>
			<div className="max-w-3xl">
				<Eyebrow>Approval desk</Eyebrow>
				<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
					Check an AI draft before it is used
				</h1>
				<p className="mt-5 text-lg text-muted-foreground leading-relaxed">
					AI drafts that would open an issue, set a target or change code wait here for a person. These four
					are made-up examples, and you can decide on them. Read the evidence first, because not every draft
					agrees with it.
				</p>
				<ReviewTabs />
			</div>
			<ol className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
				{STEPS.map((step, n) => (
					<li key={step.name} className="rounded-2xl border bg-card p-5">
						<p className="font-medium">
							{n + 1}. {step.name}
						</p>
						<p className="mt-1 text-muted-foreground text-sm">{step.what}</p>
					</li>
				))}
			</ol>
			<div className="mt-12">
				<h2 className="sr-only">Example drafts</h2>
				{desk ? (
					<ApprovalDesk key={round} source={desk} />
				) : (
					<p className="text-muted-foreground">Loading…</p>
				)}
			</div>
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
