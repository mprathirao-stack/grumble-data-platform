import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { CodeOnGitHub } from "#/components/grumble/code-on-github";
import { Section, SectionHeader } from "#/components/site/section";
import { stagger } from "#/lib/motion";

/** The project in four plain steps, each with the page that shows it. */
export function WhatItDoes({ tests }: { tests?: number }) {
	const parts = [
		{
			name: "Collects the data",
			text: "Every day it downloads the CFPB's complaint file and asks its search service for the newest complaints. It adds the CFPB's enforcement actions, bank deposits from the FDIC and state populations from the Census Bureau.",
			to: "/journey",
			link: "See a complaint go from raw to finished",
		},
		{
			name: "Checks it",
			text: `${tests ? `${tests} automatic tests` : "Automatic tests"} run each time the tables are rebuilt. They look for problems such as duplicate complaints, missing values and totals that don't add up. If one fails, the site keeps its last good data, though a few only give a warning.`,
			to: "/status",
			link: "See how recent runs went",
		},
		{
			name: "Answers questions with it",
			text: "The charts below show how complaint numbers change over time and how states and banks compare once their size is counted. The findings report goes further, with the method and the limits of each answer.",
			to: "/findings",
			link: "Read the findings",
		},
		{
			name: "Runs its own AI models",
			text: "Open AI models on the project's own machine pull penalties out of legal orders, write the weekly review and explain failed runs. None of these jobs uses an outside AI service. The models' answers are tested against known right ones, and a person approves any draft that would lead to an action.",
			to: "/quality",
			link: "See how well the AI does each job",
		},
	] as const;
	return (
		<Section id="about">
			<SectionHeader
				eyebrow="About the project"
				code="about"
				title="What Grumble does"
				lead="The CFPB's database is public, but it is one file of millions of rows that changes every day and keeps no record of what changed. Grumble keeps that record, tests the data and publishes results that can be checked."
				how="The tools are open source: dlt and Apache Iceberg collect and store the data, DuckDB and dbt turn it into tables and test them, marimo builds the report, and Airflow runs it all on a schedule."
			/>
			<ol className="mt-12 grid gap-5 md:grid-cols-2">
				{parts.map((p, i) => (
					<li key={p.name} className="reveal flex flex-col rounded-3xl border bg-card p-7" style={stagger(i)}>
						<h3 className="font-semibold text-lg tracking-tight">{p.name}</h3>
						<p className="mt-2 text-muted-foreground leading-relaxed">{p.text}</p>
						<Link
							to={p.to}
							className="mt-auto inline-flex items-center gap-1.5 pt-5 font-semibold text-brand text-sm underline-offset-4 hover:underline"
						>
							{p.link} <ArrowRight className="size-4" aria-hidden="true" />
						</Link>
					</li>
				))}
			</ol>
			<CodeOnGitHub />
		</Section>
	);
}
