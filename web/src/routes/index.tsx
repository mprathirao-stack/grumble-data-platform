import { createFileRoute } from "@tanstack/react-router";
import { Hero } from "#/components/grumble/hero";
import { HistorySection } from "#/components/grumble/history";
import { LatestDays } from "#/components/grumble/latest-days";
import { LiveFeed } from "#/components/grumble/live-feed";
import { Monthly } from "#/components/grumble/monthly";
import { Pipeline } from "#/components/grumble/pipeline";
import { Section, SectionHeader } from "#/components/site/section";
import { fmt } from "#/lib/format";
import { useReveal } from "#/lib/motion";
import { useSiteData } from "#/lib/site-data";

export const Route = createFileRoute("/")({
	head: () => ({
		meta: [
			{ title: "Grumble: an open data platform for CFPB consumer complaints" },
			{
				name: "description",
				content:
					"An open-source data platform for the CFPB consumer complaint database: daily ingestion, a lakehouse, a tested warehouse and this site.",
			},
		],
	}),
	component: Home,
});

function Home() {
	useReveal();
	const site = useSiteData();
	const data = site.status === "ready" ? site.data : null;
	return (
		<>
			<Hero data={data} />
			{site.status === "error" && (
				<p role="alert" className="mx-auto max-w-6xl px-6 pb-12 text-destructive">
					Couldn't load the published data: {site.message}
				</p>
			)}

			<Section id="latest" tone="muted">
				<SectionHeader
					eyebrow="Latest days"
					title="What came in recently"
					lead="Daily counts from the newest CFPB file. The most recent two weeks always look low at first; Grumble shades them instead of hiding them."
				/>
				<div className="mt-12">{data ? <LatestDays data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="history">
				<SectionHeader
					eyebrow="Fifteen years"
					title="Complaints per month since 2011"
					lead={
						data
							? `The three credit bureaus account for ${fmt.pct(data.summary.credit_bureau_share)} of all complaints, so they have a chart of their own. On one scale with them, every other company would be a flat line.`
							: "The three credit bureaus account for most complaints, so they have a chart of their own."
					}
				/>
				<div className="mt-12">{data ? <Monthly data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="changes" tone="muted">
				<SectionHeader
					eyebrow="History"
					title="Complaints keep changing after they're published"
					lead="The CFPB only publishes today's file, so yesterday's version of each complaint is lost. Grumble keeps every copy it downloads, plus older copies saved by the Internet Archive, and compares them."
				/>
				<div className="mt-12">{data ? <HistorySection history={data.history} /> : <Placeholder />}</div>
			</Section>

			<Section id="feed">
				<SectionHeader
					eyebrow="Daily pull"
					title="How the daily API pull compares with the file"
					lead="Each day Grumble also pulls the last 30 days from the CFPB's search API. Both come from the same database, so Grumble checks them against each other, complaint by complaint. The API also adds what the file leaves out: the time each complaint arrived."
				/>
				<div className="mt-12">{data ? <LiveFeed feed={data.api} /> : <Placeholder />}</div>
			</Section>

			<Section id="pipeline" tone="muted">
				<SectionHeader
					eyebrow="Pipeline"
					title="How today's numbers were made"
					lead="Each daily run pulls the API, and once a week takes a new copy of the CFPB file if it changed. It lands new data in the lake, rebuilds the warehouse with dbt and publishes nothing if a data test fails."
				/>
				<div className="mt-12">{data ? <Pipeline data={data} /> : <Placeholder />}</div>
			</Section>

			<footer className="border-t px-6 py-10 text-[13px] text-muted-foreground">
				<div className="mx-auto max-w-6xl space-y-2">
					<p>
						Data:{" "}
						<a
							className="underline hover:text-foreground"
							href="https://www.consumerfinance.gov/data-research/consumer-complaints/"
						>
							CFPB Consumer Complaint Database
						</a>{" "}
						(public domain, CC0). Grumble is not affiliated with the CFPB.
					</p>
					<p>
						Complaints are not a statistical sample and are not proof that a company did anything wrong.
						Compare companies only with their size in mind.
					</p>
				</div>
			</footer>
		</>
	);
}

function Placeholder() {
	return (
		<div
			role="status"
			className="flex h-72 animate-pulse items-center justify-center rounded-3xl border bg-card text-sm text-muted-foreground"
		>
			Loading the latest numbers…
		</div>
	);
}
