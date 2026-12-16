import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { RunCost } from "#/components/grumble/run-cost";
import { Eyebrow } from "#/components/site/eyebrow";
import { Section } from "#/components/site/section";
import { fmt } from "#/lib/format";
import { useReveal } from "#/lib/motion";
import {
	duration,
	type Incident,
	type Run,
	runSeconds,
	type StatusData,
	useStatusData,
} from "#/lib/status-data";
import { cn } from "#/lib/utils";

export const Route = createFileRoute("/status")({
	head: () => ({
		meta: [
			{ title: "Status · Grumble" },
			{
				name: "description",
				content:
					"Grumble's daily run: whether the data is fresh, and how every recent run went, step by step.",
			},
		],
	}),
	component: StatusPage,
});

const REPO = "https://github.com/mprathirao-stack/grumble-data-platform";

function StatusPage() {
	useReveal();
	const state = useStatusData();
	return (
		<Section>
			<div className="max-w-3xl">
				<Eyebrow>Status</Eyebrow>
				<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
					Data freshness and recent runs
				</h1>
				<p className="mt-5 text-lg text-muted-foreground leading-relaxed md:text-xl">
					A scheduled run starts every day at 11:30 UTC. It pulls the last 30 days from the CFPB API, stores
					the day's bulk file as its changes, rebuilds the warehouse and runs every data test. The site's data
					changes only if every test passes. This page is rewritten at the end of every run, including runs
					that fail.
				</p>
			</div>
			<div className="mt-12">
				{state.status === "loading" && <Note role="status">Loading the run history…</Note>}
				{state.status === "empty" && (
					<Note role="status">No scheduled run has been recorded yet. The first one will appear here.</Note>
				)}
				{state.status === "error" && <Note role="alert">Couldn't load the run history: {state.message}</Note>}
				{state.status === "ready" && <Status data={state.data} />}
			</div>
			<p className="mt-10 text-muted-foreground text-sm">
				How the run works, the objectives and the postmortems are in{" "}
				<a className="text-brand underline underline-offset-4" href={`${REPO}/blob/main/docs/operations.md`}>
					the operations guide
				</a>
				.
			</p>
		</Section>
	);
}

function Status({ data }: { data: StatusData }) {
	const { freshness, success_rate: rate } = data.objectives;
	return (
		<div className="space-y-10">
			{data.bulk_outage && <BulkOutage outage={data.bulk_outage} />}
			<div className="grid gap-5 md:grid-cols-2">
				<Objective
					met={freshness.met}
					title="Fresh data"
					target={`Target: the site's data comes from a run that finished in the last ${freshness.target_hours} hours.`}
					value={freshness.hours_since === null ? "No good run yet" : `${hoursAgo(freshness.hours_since)}`}
					detail={
						freshness.last_success_at
							? `Last good run finished ${fmt.date(freshness.last_success_at)} at ${time(freshness.last_success_at)} UTC`
							: "No run has succeeded yet"
					}
				/>
				<Objective
					met={rate.met}
					title="Runs that succeed"
					target={`Target: ${fmt.pct(rate.target)} of daily runs over ${rate.window_days} days.`}
					value={rate.rate === null ? "No runs yet" : fmt.pct(rate.rate)}
					detail={`${rate.succeeded} of ${rate.runs} runs in the last ${rate.window_days} days`}
				/>
			</div>
			<Runs runs={data.runs} />
			<RunCost runs={data.runs} />
		</div>
	);
}

function Objective(props: { met: boolean; title: string; target: string; value: string; detail: string }) {
	return (
		<div className="reveal rounded-3xl border bg-card p-7 shadow-sm">
			<div className="flex items-center gap-2 text-sm">
				{props.met ? (
					<CheckCircle2 className="size-4 text-chart-1" aria-hidden="true" />
				) : (
					<CircleAlert className="size-4 text-destructive" aria-hidden="true" />
				)}
				<span className="font-semibold">{props.title}</span>
				<span className="text-muted-foreground">· {props.met ? "on target" : "below target"}</span>
			</div>
			<p className="mt-4 font-semibold text-3xl tabular-nums tracking-tight md:text-4xl">{props.value}</p>
			<p className="mt-2 text-muted-foreground text-sm">{props.detail}</p>
			<p className="mt-4 border-t pt-4 text-muted-foreground text-xs">{props.target}</p>
		</div>
	);
}

function Runs({ runs }: { runs: Run[] }) {
	return (
		<div className="reveal overflow-x-auto rounded-3xl border bg-card shadow-sm">
			<table className="w-full text-sm">
				<caption className="px-7 pt-6 pb-2 text-left font-semibold text-lg tracking-tight">
					Recent runs{" "}
					<span className="font-normal text-muted-foreground text-sm">(newest first, times in UTC)</span>
				</caption>
				<thead className="text-left text-muted-foreground text-xs">
					<tr>
						<th className="px-7 py-3 font-medium">Finished</th>
						<th className="px-3 py-3 font-medium">Result</th>
						<th className="px-3 py-3 font-medium">Steps</th>
						<th className="px-7 py-3 text-right font-medium">Took</th>
					</tr>
				</thead>
				<tbody>
					{runs.map((run) => (
						<tr key={run.run_id} className="border-t align-top">
							<td className="whitespace-nowrap px-7 py-4 tabular-nums">
								{fmt.date(run.finished_at)} · {time(run.finished_at)}
							</td>
							<td className="px-3 py-4">
								{run.status === "succeeded" ? (
									<span className="inline-flex items-center gap-1.5">
										<CheckCircle2 className="size-4 text-chart-1" aria-hidden="true" />
										Succeeded
									</span>
								) : (
									<span className="inline-flex items-center gap-1.5">
										<CircleAlert className="size-4 text-destructive" aria-hidden="true" />
										Failed at {run.failed_step}
									</span>
								)}
								{run.status === "failed" && (
									<p className="mt-1 max-w-md text-muted-foreground text-xs">{failure(run)}</p>
								)}
								{run.incident && <IncidentDraft incident={run.incident} />}
							</td>
							<td className="px-3 py-4">
								<StepStrip run={run} />
							</td>
							<td className="whitespace-nowrap px-7 py-4 text-right tabular-nums">
								{duration(runSeconds(run))}
							</td>
						</tr>
					))}
				</tbody>
			</table>
			<p className="flex flex-wrap gap-4 border-t px-7 py-4 text-muted-foreground text-xs">
				<Key className="bg-chart-1">step passed</Key>
				<Key className="bg-destructive">step failed</Key>
				<Key className="border bg-muted">did not run</Key>
			</p>
		</div>
	);
}

/** The CFPB's bulk file is missing: what the runs do meanwhile, and until when. */
function BulkOutage({ outage }: { outage: NonNullable<StatusData["bulk_outage"]> }) {
	const since = new Date(outage.since);
	const until = new Date(since.getTime() + outage.grace_days * 86_400_000);
	return (
		<div role="status" className="rounded-3xl border border-chart-3/40 bg-card p-7 text-sm leading-relaxed">
			<p className="flex items-center gap-2 font-medium text-base">
				<CircleAlert className="size-5 text-chart-3" aria-hidden="true" />
				The CFPB's bulk file has been unavailable since {fmt.date(outage.since)}
			</p>
			<p className="mt-2 text-muted-foreground">
				Runs go on without it: new complaints still arrive each day from the CFPB's API, and the complaint
				histories keep the last copy that was downloaded. If the file is still missing after{" "}
				{fmt.date(until.toISOString())}, runs will fail, so the data can't go stale without anyone noticing.
				Last checked {fmt.date(outage.last_checked)} at {time(outage.last_checked)} UTC: {outage.error}.
			</p>
		</div>
	);
}

/** A local model's draft of what went wrong, closed by default; every line it cites is shown. */
function IncidentDraft({ incident }: { incident: Incident }) {
	return (
		<details className="mt-2 max-w-xl text-xs">
			<summary className="cursor-pointer font-medium text-foreground">
				Likely cause ({incident.person ? "checked by a person" : "draft"}):{" "}
				{incident.person?.text
					? (incident.person.text.split("\n")[0] ?? "").replace(/^Likely cause: /, "")
					: incident.cause}
			</summary>
			<div className="mt-2 space-y-3 rounded-2xl border bg-muted/40 p-4">
				<p className="text-muted-foreground leading-relaxed">
					Drafted by a local AI model from this run's logs, using tools that can only read.{" "}
					{incident.person
						? incident.person.text
							? "A person corrected it; their version comes first."
							: "A person checked it and agreed."
						: "Not yet confirmed by a person."}{" "}
					Each statement shows the log lines it came from; statements that cited lines the model never saw, or
					numbers that aren't in those lines, were removed
					{incident.dropped_claims > 0 && ` (${incident.dropped_claims} here)`}. It looked at:{" "}
					{incident.tool_calls.join(", ")}.
				</p>
				{incident.person?.text && (
					<p className="whitespace-pre-line text-sm leading-relaxed">{incident.person.text}</p>
				)}
				{incident.person?.text && <p className="font-medium">The model's draft</p>}
				{incident.cause_text && <p className="text-sm leading-relaxed">{incident.cause_text}</p>}
				<Cited evidence={incident.cause_evidence} />
				{incident.claims.length > 0 && (
					<div>
						<p className="font-medium">What the logs show</p>
						<ul className="mt-1 space-y-2">
							{incident.claims.map((claim) => (
								<li key={claim.text}>
									{claim.text}
									<Cited evidence={claim.evidence} />
								</li>
							))}
						</ul>
					</div>
				)}
				{incident.checks.length > 0 && (
					<div>
						<p className="font-medium">Worth checking next</p>
						<ul className="mt-1 list-disc space-y-1 pl-4">
							{incident.checks.map((check) => (
								<li key={check}>{check}</li>
							))}
						</ul>
					</div>
				)}
			</div>
		</details>
	);
}

function Cited({ evidence }: { evidence: Incident["cause_evidence"] }) {
	return (
		<ul className="mt-1 space-y-0.5" aria-label="Evidence">
			{evidence.map((line) => (
				<li
					key={line.id}
					className="overflow-x-auto whitespace-pre-wrap break-words rounded-md bg-background px-2 py-1 font-mono text-[11px] text-muted-foreground"
				>
					<span className="text-foreground">{line.id}</span> {line.text}
				</li>
			))}
		</ul>
	);
}

/** One small square per step, in pipeline order; each names itself for screen readers and on hover. */
function StepStrip({ run }: { run: Run }) {
	return (
		<ol className="flex gap-1" aria-label="Steps">
			{run.steps.map((s) => {
				const label = `${s.step}: ${s.status}${s.seconds === null ? "" : ` (${duration(s.seconds)})`}`;
				return (
					<li
						key={s.step}
						title={label}
						className={cn(
							"size-3.5 rounded-[4px]",
							s.status === "ok" && "bg-chart-1",
							s.status === "failed" && "bg-destructive",
							s.status === "not run" && "border bg-muted",
						)}
					>
						<span className="sr-only">{label}</span>
					</li>
				);
			})}
		</ol>
	);
}

function Key({ className, children }: { className: string; children: ReactNode }) {
	return (
		<span className="inline-flex items-center gap-1.5">
			<span className={cn("size-3 rounded-[3px]", className)} aria-hidden="true" />
			{children}
		</span>
	);
}

function Note({ role, children }: { role: "status" | "alert"; children: ReactNode }) {
	return (
		<div role={role} className="rounded-3xl border bg-card p-7 text-muted-foreground text-sm">
			{children}
		</div>
	);
}

function failure(run: Run) {
	const step = run.steps.find((s) => s.step === run.failed_step);
	if (!step) return "";
	return step.status === "not run"
		? "This step never started."
		: (step.error ?? "No error message was recorded.");
}

function time(iso: string) {
	return new Date(iso).toLocaleTimeString("en-US", {
		hour: "2-digit",
		minute: "2-digit",
		hour12: false,
		timeZone: "UTC",
	});
}

function hoursAgo(hours: number) {
	return hours < 1
		? "Under an hour old"
		: hours < 48
			? `${Math.round(hours)} hours old`
			: `${Math.round(hours / 24)} days old`;
}
