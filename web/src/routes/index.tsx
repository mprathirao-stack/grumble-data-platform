import { createFileRoute, Link } from "@tanstack/react-router";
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
import { WhatItDoes } from "#/components/grumble/what-it-does";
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

			<WhatItDoes tests={data?.pipeline.tests} />

			<Section id="latest" tone="muted">
				<SectionHeader
					eyebrow="Latest days"
					code="latest"
					title="What came in recently"
					lead="How many complaints arrived each day over the last two months. The newest days always look low, because the CFPB publishes a complaint only once the company responds or 15 days pass. The chart shades those days so nobody reads them as a real drop."
					how="The counts come from the CFPB's full complaint file, which is checked every morning and downloaded again when it has changed. Every complaint is then counted again."
				/>
				<div className="mt-12">{data ? <LatestDays data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="forecast">
				<SectionHeader
					eyebrow="Forecast"
					code="forecast"
					title="How many complaints the coming days will bring"
					lead="An estimate for each coming day, and for the recent days whose complaints are still being published. Knowing what a normal week looks like makes an unusual one easier to spot."
					how="The forecast was tested by running it from past dates and comparing it with what then came in. It is also measured against a simple guess: that each day repeats the same day last week. If the forecast can't beat that guess, the section says so."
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
					code="trends"
					title="Complaints per month since 2011"
					lead={
						data
							? `The three credit bureaus, which keep people's credit records, account for ${fmt.pct(data.summary.credit_bureau_share)} of all complaints. On a shared chart they would hide everyone else, so banks, lenders and debt collectors have a separate one.`
							: "The three credit bureaus, which keep people's credit records, account for most complaints. On a shared chart they would hide everyone else, so they have a separate one."
					}
					how={
						"The CFPB has renamed its product categories several times since 2011. A reviewed list maps every old name to one stable group, so a renamed category doesn't look like a sudden change."
					}
				/>
				<div className="mt-12">{data ? <Monthly data={data} /> : <Placeholder />}</div>
			</Section>

			<Section id="fair">
				<SectionHeader
					eyebrow="Fair comparisons"
					code="compare"
					title="Complaints scaled to size"
					lead="Big states and big banks get more complaints because they serve more people. Dividing by size gives a fairer comparison: complaints per 100,000 people for states, and per $1 billion of deposits for banks."
					how="The complaints are combined with two other public sources: the Census Bureau's population estimates and the FDIC's list of bank deposits. The complaints and the FDIC list share no bank ID, so banks are matched by name using rules, with a short reviewed list for the ones the rules miss."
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
					code="enforcement"
					title="Do complaints rise before the CFPB acts?"
					lead="The CFPB can take action against a company it believes has broken a consumer finance law, for example by filing a lawsuit or agreeing an order with a penalty. If complaints climbed beforehand, they could work as an early warning. This section tests that idea."
					how="Each company is compared with others of about the same size that faced no action, over the same months, so a rise across the whole industry isn't mistaken for a warning. Even a clear rise would not prove that complaints led to the action."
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
					code="changes"
					title="Complaints keep changing after they're published"
					lead="Companies update their answers, categories are corrected and some complaints are removed. The CFPB's file shows only the latest version, so a download today can't show what it said before. Grumble keeps that history."
					how="Grumble saves a copy of the file each day, adds older copies kept by the Internet Archive and compares them. For each new copy it stores only what changed since the last one, and keeps that only if the full file can be rebuilt from it exactly."
				/>
				<div className="mt-12">{data ? <HistorySection history={data.history} /> : <Placeholder />}</div>
			</Section>

			<Section id="feed" tone="muted">
				<SectionHeader
					eyebrow="Daily pull"
					code="feed"
					title="How two CFPB sources compare"
					lead="The CFPB offers the same complaints in two ways: one large file, and a search service that programs can ask for records (an API). Grumble collects both and compares them complaint by complaint. A difference would be a sign that something was lost or misread."
					how="Each day's request covers the last 30 days and is checked against the file downloaded the same day. The search service also gives the time each complaint arrived, which the file leaves out. The chart below uses those times."
				/>
				<div className="mt-12">{data ? <LiveFeed feed={data.api} /> : <Placeholder />}</div>
			</Section>

			<Section id="pipeline">
				<SectionHeader
					eyebrow="Pipeline"
					code="pipeline"
					title="How today's numbers were made"
					lead="A pipeline is the set of automatic steps that turns the CFPB's raw file into the numbers on this site. It runs every day. If a test fails, the site keeps the last good data instead of showing a wrong number. A few tests only give a warning."
					how={
						<>
							Each step has one job, so a problem can be traced to one place. Bronze, silver and gold are
							common names for data as received, cleaned, and organized for use.{" "}
							<Link to="/journey" className="text-brand underline underline-offset-4">
								Follow real complaints through the steps
							</Link>
							.
						</>
					}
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
						A complaint is one person's account, not a finding about a company, and complaints are not a
						statistical sample. Compare companies only with their size in mind.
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
