import { createFileRoute } from "@tanstack/react-router";
import { NotYet } from "#/components/grumble/coming-soon";
import { DataTabs } from "#/components/grumble/data-tabs";
import { PageHeader } from "#/components/site/page-header";
import { Section } from "#/components/site/section";
import { fmt } from "#/lib/format";
import { fileSize, type TableIndex, useTables } from "#/lib/table-data";

export const Route = createFileRoute("/tables")({
	head: () => ({
		meta: [
			{ title: "Download the tables · Grumble" },
			{
				name: "description",
				content:
					"Every published Grumble table as Parquet and CSV, with its description, grain, freshness, columns and row count.",
			},
		],
	}),
	component: TablesPage,
});

function TablesPage() {
	const state = useTables();
	return (
		<Section>
			<PageHeader
				code="tables"
				eyebrow="Data"
				title="Download the tables"
				lead="The finished tables behind this site, free to download and rebuilt each day. Open one in a spreadsheet, or use it in your own analysis."
				how="The start of a table's name says what kind it is: dim is a list, such as companies; fct has one row per event; agg holds totals ready for a chart; and bridge links two tables. Each table states what one row means, how fresh it is and what every column holds. CSV opens in a spreadsheet. Parquet is a smaller format for data tools such as DuckDB, Polars, pandas and Spark."
			>
				<DataTabs />
			</PageHeader>
			<div className="mt-10">
				{state.status === "loading" && <p className="text-muted-foreground">Loading…</p>}
				{state.status === "missing" && <NotYet>The tables arrive with the next daily run.</NotYet>}
				{state.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the list of tables: {state.message}
					</p>
				)}
				{state.status === "ready" && <TableList index={state.data} />}
			</div>
		</Section>
	);
}

function TableList({ index }: { index: TableIndex }) {
	return (
		<>
			<ul className="grid gap-5" aria-label="Tables">
				{index.tables.map((t) => (
					<li key={`${t.schema}.${t.name}`} className="min-w-0 rounded-3xl border bg-card p-6 shadow-sm">
						<div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
							<h2 className="min-w-0 break-words font-mono font-semibold text-base">
								<span className="text-muted-foreground">{t.schema}.</span>
								{t.name}
							</h2>
							<p className="text-muted-foreground text-sm tabular-nums">{fmt.full(t.rows)} rows</p>
						</div>
						{t.description && <p className="mt-2 max-w-3xl break-words leading-relaxed">{t.description}</p>}
						<dl className="mt-3 grid max-w-3xl gap-1 text-sm">
							{t.grain && (
								<div>
									<dt className="inline font-semibold">One row: </dt>
									<dd className="inline text-muted-foreground">{t.grain}</dd>
								</div>
							)}
							{t.freshness && (
								<div>
									<dt className="inline font-semibold">Freshness: </dt>
									<dd className="inline text-muted-foreground">{t.freshness}</dd>
								</div>
							)}
						</dl>
						<div className="mt-4 flex flex-wrap gap-3">
							{t.files.map((f) => (
								<a
									key={f.path}
									href={`/data/${f.path}`}
									download
									className="rounded-full border px-4 py-1.5 font-medium text-sm hover:bg-muted"
								>
									{f.path.endsWith(".gz") ? "CSV (gzip)" : f.format === "csv" ? "CSV" : "Parquet"}
									<span className="text-muted-foreground"> · {fileSize(f.bytes)}</span>
									<span className="sr-only"> of {t.name}</span>
								</a>
							))}
						</div>
						<details className="mt-4">
							<summary className="cursor-pointer text-muted-foreground text-sm hover:text-foreground">
								{t.columns.length} columns<span className="sr-only"> of {t.name}</span>
							</summary>
							<div className="mt-3 overflow-x-auto">
								<table className="w-full text-left text-sm">
									<thead>
										<tr className="border-b">
											<th className="py-2 pr-4 font-semibold">Column</th>
											<th className="py-2 pr-4 font-semibold">Type</th>
											<th className="py-2 font-semibold">Meaning</th>
										</tr>
									</thead>
									<tbody>
										{t.columns.map((c) => (
											<tr key={c.name} className="border-t align-top">
												<td className="py-2 pr-4 font-mono">{c.name}</td>
												<td className="py-2 pr-4 font-mono text-muted-foreground">{c.type.toLowerCase()}</td>
												<td className="py-2 text-muted-foreground">{c.description || "–"}</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						</details>
					</li>
				))}
			</ul>
			{index.not_published.length > 0 && (
				<div className="mt-12 max-w-3xl">
					<h2 className="font-medium text-2xl tracking-tight">Not published here</h2>
					<ul className="mt-4 grid gap-3">
						{index.not_published.map((t) => (
							<li key={t.name}>
								<span className="font-mono font-semibold">{t.name}</span>
								<span className="text-muted-foreground">
									{" "}
									({fmt.full(t.rows)} rows). {t.reason}
								</span>
							</li>
						))}
					</ul>
				</div>
			)}
		</>
	);
}
