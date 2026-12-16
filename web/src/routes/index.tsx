import { createFileRoute } from "@tanstack/react-router";
import { useEffect } from "react";
import { BeforeEnforcement } from "#/components/grumble/before-enforcement";
import { NotYet } from "#/components/grumble/coming-soon";
import { FairComparisons } from "#/components/grumble/fair-comparisons";
import { Hero } from "#/components/grumble/hero";
import { HistorySection } from "#/components/grumble/history";
import { LatestDays } from "#/components/grumble/latest-days";
import { LiveFeed } from "#/components/grumble/live-feed";
import { Monthly } from "#/components/grumble/monthly";
import { Pipeline } from "#/components/grumble/pipeline";
import { RunNotice } from "#/components/grumble/run-notice";
import { SectionNav } from "#/components/grumble/section-nav";
import { VolumeForecast } from "#/components/grumble/volume-forecast";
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
					"An open-source data platform for the CFPB consumer complaint database: a daily API pull, a daily copy of the bulk file stored as its changes, an Iceberg lake, a dbt warehouse with data tests, and this site.",
			},
		],
	}),
	component: Home,
});

function Home() {
	useReveal();
	const site = useSiteData();
	const data = site.status === "ready" ? site.data : null;
	useScrollToHashWhenDrawn(data !== null);
	return (
		<>
			<RunNotice />
			<Hero data={data} />
			<SectionNav
				notYet={
					new Set(
						data
							? [
									!data.forecast && "forecast",
									!data.fair && "fair",
									!data.before_enforcement && "enforcement",
									!data.api && "feed",
								].filter((id): id is string => typeof id === "string")
							: [],
					)
				}
			/>
			{site.status === "error" && (
				<p role="alert" className="mx-auto max-w-6xl px-6 pb-12 text-destructive">
					Couldn't load the published data: {site.message}
				</p>
			)}

			<Section id="latest" tone="muted">
				<SectionHeader
					eyebrow="Latest days"
					title="What came in recently"
					lead="Daily counts from today's copy of the CFPB bulk file, read every morning. Complaints from the last three weeks are still being published, so those days look low at first and the chart shades them."
				/>
				<div className="mt-12">{data ? <LatestDays data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="forecast">
				<SectionHeader
					eyebrow="Forecast"
					title="How many complaints the coming days will bring"
					lead="A forecast of complaints per day, which also estimates where the still-filling recent days will end up. It is tested the way it would have been used: forecasts from past starting points, scored against what came in, beside the simplest rule there is, repeating last week."
				/>
				<div className="mt-12">
					{data ? (
						data.forecast ? (
							<VolumeForecast forecast={data.forecast} />
						) : (
							<NotYet>The forecast arrives with the next daily run.</NotYet>
						)
					) : (
						<Placeholder />
					)}
				</div>
			</Section>

			<Section id="history" tone="muted">
				<SectionHeader
					eyebrow="Trends"
					title="Complaints per month since 2011"
					lead={
						data
							? `The three credit bureaus account for ${fmt.pct(data.summary.credit_bureau_share)} of all complaints, so they have a chart of their own. On one scale with them, every other company would be a flat line.`
							: "The three credit bureaus account for most complaints, so they have a chart of their own."
					}
				/>
				<div className="mt-12">{data ? <Monthly data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="fair">
				<SectionHeader
					eyebrow="Fair comparisons"
					title="Complaints scaled to size"
					lead="Raw counts mostly rank states and banks by how big they are. Here states are compared per 100,000 people (Census Bureau) and the largest banks per $1 billion of deposits (FDIC)."
				/>
				<div className="mt-12">
					{data ? (
						data.fair ? (
							<FairComparisons fair={data.fair} />
						) : (
							<NotYet>State and bank comparisons arrive with the next daily run.</NotYet>
						)
					) : (
						<Placeholder />
					)}
				</div>
			</Section>

			<Section id="enforcement" tone="muted">
				<SectionHeader
					eyebrow="Enforcement"
					title="Do complaints rise before the CFPB acts?"
					lead="Each enforcement action matched to a complaint company is compared with peer companies of the same size that faced no action, over the same months. A rise before an action would be a correlation, not proof that complaints led to it."
				/>
				<div className="mt-12">
					{data ? (
						data.before_enforcement ? (
							<BeforeEnforcement study={data.before_enforcement} />
						) : (
							<NotYet>The enforcement study arrives with the next daily run.</NotYet>
						)
					) : (
						<Placeholder />
					)}
				</div>
			</Section>

			<Section id="changes">
				<SectionHeader
					eyebrow="Changes"
					title="Complaints keep changing after they're published"
					lead="The CFPB publishes only the current version of its bulk file, so earlier versions of each complaint are lost. Grumble stores a copy of the file every day, adds older copies saved by the Internet Archive, and compares them."
				/>
				<div className="mt-12">{data ? <HistorySection history={data.history} /> : <Placeholder />}</div>
			</Section>

			<Section id="feed" tone="muted">
				<SectionHeader
					eyebrow="Daily pull"
					title="How the daily API pull compares with the bulk file"
					lead="Each day Grumble also pulls the last 30 days from the CFPB's search API. Both come from the same database, so Grumble checks the pull, complaint by complaint, against a copy of the bulk file downloaded the same day. The API also adds what the file leaves out: the time each complaint arrived."
				/>
				<div className="mt-12">{data ? <LiveFeed feed={data.api} /> : <Placeholder />}</div>
			</Section>

			<Section id="pipeline">
				<SectionHeader
					eyebrow="Pipeline"
					title="How today's numbers were made"
					lead="Each daily run pulls the API and stores the day's CFPB file as its changes since the last copy. It lands new data in the lake, rebuilds the warehouse with dbt and runs every data test. If any test fails, the site keeps the previous data."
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

/** A link to a section (/#fair) from another page or a bookmark jumps before the charts above it are
 * drawn, so it lands in the wrong place once they push the section down. Scroll again once the data
 * is in and the page has laid out. */
function useScrollToHashWhenDrawn(ready: boolean) {
	useEffect(() => {
		if (!ready) return;
		const id = decodeURIComponent(window.location.hash.slice(1));
		if (!id) return;
		let frame = requestAnimationFrame(() => {
			frame = requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: "start" }));
		});
		return () => cancelAnimationFrame(frame);
	}, [ready]);
}
