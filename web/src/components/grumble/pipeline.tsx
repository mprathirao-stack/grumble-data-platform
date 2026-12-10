import { CheckCircle2, CircleAlert } from "lucide-react";
import { fmt } from "#/lib/format";
import { stagger } from "#/lib/motion";
import type { SiteData } from "#/lib/site-data";
import { LakeCommits } from "./lake-commits";

const STAGES = [
	{ name: "Download", detail: "CFPB bulk file, only when it changed; size and SHA-256 recorded" },
	{ name: "Bronze", detail: "Every row as published, all text, in an Iceberg table: one commit per release" },
	{ name: "Silver", detail: "Typed and cleaned: the current state of each complaint" },
	{ name: "Gold", detail: "Star schema: complaints fact, company, product and date dimensions" },
	{ name: "Publish", detail: "Small files for this page, each under 5 MB" },
];

/** The pipeline control room: the last run's numbers, its stages, and every dbt model and test. */
export function Pipeline({ data }: { data: SiteData }) {
	const p = data.pipeline;
	const allPassed = p.tests_passed + p.tests_warned === p.tests;
	const warned = p.tests_warned > 0 ? `, ${p.tests_warned} warning${p.tests_warned === 1 ? "" : "s"}` : "";
	const models = p.steps.filter((s) => s.kind === "model");
	return (
		<div className="space-y-5">
			<dl className="reveal grid overflow-hidden rounded-3xl border bg-card shadow-sm sm:grid-cols-2 lg:grid-cols-5">
				<Kpi
					label="CFPB file published"
					value={data.source.last_modified ? fmt.date(data.source.last_modified) : "—"}
				/>
				<Kpi label="Rows loaded" value={fmt.full(data.summary.complaints)} />
				<Kpi label="Tables built" value={String(p.models)} />
				<Kpi
					label="Data tests"
					value={`${p.tests_passed} / ${p.tests}`}
					status={
						<span className="inline-flex items-center gap-1 font-semibold text-[13px] text-muted-foreground">
							{allPassed ? (
								<CheckCircle2 className="size-4 text-chart-1" aria-hidden="true" />
							) : (
								<CircleAlert className="size-4 text-destructive" aria-hidden="true" />
							)}
							{allPassed ? `all passing${warned}` : "some failing"}
						</span>
					}
				/>
				<Kpi label="Warehouse build" value={`${p.elapsed_seconds.toFixed(1)} s`} />
			</dl>

			<ol className="grid gap-3 md:grid-cols-5">
				{STAGES.map((s, i) => (
					<li key={s.name} className="reveal relative rounded-2xl border bg-paper/50 p-5" style={stagger(i)}>
						<span className="flex size-7 items-center justify-center rounded-full bg-brand font-semibold text-[13px] text-brand-foreground">
							{i + 1}
						</span>
						<p className="mt-3 font-semibold">{s.name}</p>
						<p className="mt-1 text-[13px] text-muted-foreground leading-snug">{s.detail}</p>
					</li>
				))}
			</ol>

			{data.lake && <LakeCommits lake={data.lake} />}

			<div className="reveal overflow-hidden rounded-3xl border bg-card shadow-sm">
				<div className="flex flex-wrap items-baseline justify-between gap-2 border-b px-6 py-4">
					<p className="font-semibold">Last warehouse build</p>
					<p className="text-[13px] text-muted-foreground">
						Finished <time dateTime={p.finished_at}>{fmt.date(p.finished_at)}</time> · dbt on DuckDB ·{" "}
						<a href="/data/dbt/" className="font-semibold text-brand underline-offset-4 hover:underline">
							Browse the warehouse docs and lineage
						</a>
					</p>
				</div>
				<table className="w-full text-left text-[13px]">
					<thead className="bg-muted/60">
						<tr>
							<th className="px-6 py-2 font-semibold">Model</th>
							<th className="px-6 py-2 font-semibold">Layer</th>
							<th className="px-6 py-2 text-right font-semibold">Seconds</th>
							<th className="px-6 py-2 font-semibold">Result</th>
						</tr>
					</thead>
					<tbody>
						{models.map((m) => (
							<tr key={m.name} className="border-t">
								<td className="px-6 py-2 font-mono">{m.name}</td>
								<td className="px-6 py-2 text-muted-foreground">
									{m.name.startsWith("stg_") ? "silver" : "gold"}
								</td>
								<td className="px-6 py-2 text-right tabular-nums">{m.seconds.toFixed(2)}</td>
								<td className="px-6 py-2">
									<span className="inline-flex items-center gap-1">
										{m.status === "success" ? (
											<CheckCircle2 className="size-4 text-chart-1" aria-hidden="true" />
										) : (
											<CircleAlert className="size-4 text-destructive" aria-hidden="true" />
										)}
										{m.status === "success" ? "built" : m.status}
									</span>
								</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

function Kpi({ label, value, status }: { label: string; value: string; status?: React.ReactNode }) {
	return (
		<div className="border-b px-6 py-5 sm:border-r lg:border-b-0 lg:last:border-r-0">
			<dt className="font-semibold text-[13px] text-muted-foreground">{label}</dt>
			<dd className="mt-1 font-semibold text-2xl tracking-tight">{value}</dd>
			{status && <dd className="mt-1">{status}</dd>}
		</div>
	);
}
