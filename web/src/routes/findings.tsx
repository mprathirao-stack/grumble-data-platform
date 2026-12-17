import { createFileRoute } from "@tanstack/react-router";
import { NotebookFrame } from "#/components/grumble/notebook-frame";
import { PageHeader } from "#/components/site/page-header";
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
			<PageHeader
				code="findings"
				eyebrow="Findings"
				title="Findings report"
				lead={
					<>
						Eight things the complaint data shows, each with its numbers and caveats, and a list of what the
						data can't tell. You can also{" "}
						<a href={REPORT} className="text-brand underline underline-offset-4">
							open the report on its own
						</a>
						, for example to print it.
					</>
				}
				how="The report is a marimo notebook, which keeps the explanation and the code that produces it in one document. Every number is worked out again from the newest data each day, and none is typed in by hand. The button below shows the code."
			/>
			<div className="relative mt-10">
				<NotebookFrame src={REPORT} title="Findings report" />
			</div>
		</Section>
	);
}
