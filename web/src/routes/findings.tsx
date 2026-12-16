import { createFileRoute } from "@tanstack/react-router";
import { NotebookFrame } from "#/components/grumble/notebook-frame";
import { Eyebrow } from "#/components/site/eyebrow";
import { Section } from "#/components/site/section";

const REPORT = "/data/findings/";

export const Route = createFileRoute("/findings")({
	head: () => ({
		meta: [
			{ title: "Findings · Grumble" },
			{
				name: "description",
				content:
					"What the CFPB's consumer complaints show, with every number computed from the warehouse and its limits stated.",
			},
		],
	}),
	component: FindingsPage,
});

function FindingsPage() {
	return (
		<Section>
			<div className="max-w-3xl">
				<Eyebrow>Findings</Eyebrow>
				<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
					Findings report
				</h1>
				<p className="mt-5 text-lg text-muted-foreground leading-relaxed">
					Every number below is computed from the warehouse by a marimo notebook. You can also{" "}
					<a href={REPORT} className="text-brand underline underline-offset-4">
						open it on its own
					</a>
					, for example to print it.
				</p>
			</div>
			<div className="relative mt-10">
				<NotebookFrame src={REPORT} title="Findings report" />
			</div>
		</Section>
	);
}
