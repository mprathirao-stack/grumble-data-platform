import { createFileRoute, Link } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { NotYet } from "#/components/grumble/coming-soon";
import { DataTabs } from "#/components/grumble/data-tabs";
import { Eyebrow } from "#/components/site/eyebrow";
import { Section } from "#/components/site/section";
import { Button } from "#/components/ui/button";
import { fmt } from "#/lib/format";
import { ENGINE_MB, EXAMPLES, percent, type Result, SHOWN_ROWS, show, toCsv } from "#/lib/sql";
import type { Engine } from "#/lib/sql-engine";
import { type TableIndex, useTables } from "#/lib/table-data";

export const Route = createFileRoute("/sql")({
	head: () => ({
		meta: [
			{ title: "Query the tables with SQL · Grumble" },
			{
				name: "description",
				content:
					"Run SQL on Grumble's published tables in your browser with DuckDB: no server, no account, and download the result as CSV.",
			},
		],
	}),
	component: SqlPage,
});

function SqlPage() {
	const tables = useTables();
	return (
		<Section>
			<div className="max-w-3xl">
				<Eyebrow>Data</Eyebrow>
				<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
					Query the tables with SQL
				</h1>
				<p className="mt-5 text-lg text-muted-foreground leading-relaxed">
					DuckDB runs here, in your browser, on the same Parquet files as the downloads. Queries never leave
					this page. Name a table on its own (<code className="font-mono text-base">dim_company</code>) or
					with its schema (<code className="font-mono text-base">gold.dim_company</code>).
				</p>
				<DataTabs />
			</div>
			<div className="mt-10">
				{tables.status === "loading" && <p className="text-muted-foreground">Loading the list of tables…</p>}
				{tables.status === "missing" && <NotYet>The tables to query arrive with the next daily run.</NotYet>}
				{tables.status === "error" && (
					<p role="alert" className="text-destructive">
						Couldn't load the list of tables: {tables.message}
					</p>
				)}
				{tables.status === "ready" && <Workbench index={tables.data} />}
			</div>
		</Section>
	);
}

type EngineState =
	| { status: "loading"; loaded: number; total: number }
	| { status: "ready" }
	| { status: "failed"; message: string };

type Outcome = { status: "none" } | { status: "error"; message: string } | { status: "done"; result: Result };

function Workbench({ index }: { index: TableIndex }) {
	const [engine, setEngine] = useState<EngineState>({ status: "loading", loaded: 0, total: 0 });
	const [sql, setSql] = useState<string>(EXAMPLES[0].sql);
	const [queued, setQueued] = useState(false);
	const [running, setRunning] = useState(false);
	const [outcome, setOutcome] = useState<Outcome>({ status: "none" });
	const db = useRef<Engine | null>(null);
	const live = useRef(true);

	const start = useCallback(() => {
		setEngine({ status: "loading", loaded: 0, total: 0 });
		import("#/lib/sql-engine")
			.then(({ startEngine }) =>
				startEngine(index, (loaded, total) => {
					if (live.current) setEngine({ status: "loading", loaded, total });
				}),
			)
			.then((e) => {
				db.current = e;
				if (live.current) setEngine({ status: "ready" });
			})
			.catch((error: unknown) => {
				console.error("query engine failed to start", error);
				if (live.current) {
					setQueued(false);
					setEngine({ status: "failed", message: error instanceof Error ? error.message : String(error) });
				}
			});
	}, [index]);

	useEffect(() => {
		live.current = true;
		start();
		return () => {
			live.current = false;
		};
	}, [start]);

	const run = useCallback(async (text: string) => {
		const e = db.current;
		if (!e) return;
		setRunning(true);
		try {
			const result = await e.run(text);
			if (live.current) setOutcome({ status: "done", result });
		} catch (error: unknown) {
			if (live.current)
				setOutcome({ status: "error", message: error instanceof Error ? error.message : String(error) });
		} finally {
			if (live.current) setRunning(false);
		}
	}, []);

	// a query asked for while the engine was downloading runs as soon as it is ready
	useEffect(() => {
		if (engine.status === "ready" && queued) {
			setQueued(false);
			void run(sql);
		}
	}, [engine.status, queued, run, sql]);

	const submit = () => {
		if (engine.status === "ready") void run(sql);
		else if (engine.status === "loading") setQueued(true);
	};

	return (
		<div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
			<div className="min-w-0 space-y-5">
				<EngineStatus engine={engine} onRetry={start} />
				<div>
					<p className="font-medium text-[13px] text-muted-foreground">Examples</p>
					<div className="mt-2 flex flex-wrap gap-2">
						{EXAMPLES.map((x) => (
							<button
								key={x.label}
								type="button"
								onClick={() => setSql(x.sql)}
								className="rounded-full border bg-background px-3.5 py-1.5 font-medium text-sm hover:bg-muted"
							>
								{x.label}
							</button>
						))}
					</div>
				</div>
				<div>
					<label htmlFor="sql" className="font-medium text-[13px] text-muted-foreground">
						SQL
					</label>
					<textarea
						id="sql"
						value={sql}
						onChange={(e) => setSql(e.target.value)}
						onKeyDown={(e) => {
							if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
								e.preventDefault();
								submit();
							}
						}}
						spellCheck={false}
						rows={9}
						className="mt-2 w-full rounded-2xl border bg-card p-4 font-mono text-sm leading-relaxed shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
					/>
					<div className="mt-3 flex flex-wrap items-center gap-3">
						<Button onClick={submit} disabled={engine.status === "failed" || running || queued}>
							{running ? "Running…" : queued ? "Will run when ready" : "Run"}
						</Button>
						<span className="text-[13px] text-muted-foreground">or Ctrl+Enter (⌘+Enter on a Mac)</span>
					</div>
				</div>
				<Outcome outcome={outcome} />
			</div>
			<TableList index={index} />
		</div>
	);
}

function EngineStatus({ engine, onRetry }: { engine: EngineState; onRetry: () => void }) {
	if (engine.status === "failed") {
		return (
			<div role="alert" className="rounded-2xl border border-destructive/40 bg-card p-5">
				<p className="font-semibold">The query engine didn't load.</p>
				<p className="mt-1 text-muted-foreground text-sm">{engine.message}</p>
				<div className="mt-4 flex flex-wrap items-center gap-3">
					<Button onClick={onRetry}>Try again</Button>
					<Link to="/tables" className="text-sm underline underline-offset-4">
						Or download the tables and query them in your own tools
					</Link>
				</div>
			</div>
		);
	}
	if (engine.status === "ready") {
		return (
			<p role="status" className="text-[13px] text-muted-foreground">
				<span className="mr-2 inline-block size-2 rounded-full bg-emerald-600" aria-hidden="true" />
				Query engine ready.
			</p>
		);
	}
	const pct = percent(engine.loaded, engine.total);
	const starting = engine.total > 0 && engine.loaded >= engine.total;
	return (
		<div role="status" className="rounded-2xl border bg-card p-5">
			<p className="font-medium text-sm">
				{starting
					? "Starting the query engine…"
					: `Downloading the query engine (about ${ENGINE_MB} MB, once; your browser keeps it for next time): ${pct}%`}
			</p>
			<div
				className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted"
				role="progressbar"
				aria-label="Query engine download"
				aria-valuemin={0}
				aria-valuemax={100}
				aria-valuenow={pct}
			>
				<div
					className="h-full rounded-full bg-brand transition-[width]"
					style={{ width: `${starting ? 100 : pct}%` }}
				/>
			</div>
			<p className="mt-3 text-[13px] text-muted-foreground">
				You can write a query now; it runs as soon as the engine is ready.
			</p>
		</div>
	);
}

function Outcome({ outcome }: { outcome: Outcome }) {
	if (outcome.status === "none") return null;
	if (outcome.status === "error") {
		return (
			<div role="alert" className="rounded-2xl border border-destructive/40 bg-card p-5">
				<p className="font-semibold">The query failed.</p>
				<pre className="mt-2 whitespace-pre-wrap font-mono text-muted-foreground text-sm">
					{outcome.message}
				</pre>
			</div>
		);
	}
	const { result } = outcome;
	const shown = result.rows.slice(0, SHOWN_ROWS);
	const download = () => {
		const url = URL.createObjectURL(new Blob([toCsv(result)], { type: "text/csv" }));
		const a = document.createElement("a");
		a.href = url;
		a.download = "grumble-query.csv";
		a.click();
		URL.revokeObjectURL(url);
	};
	return (
		<div className="rounded-3xl border bg-card shadow-sm">
			<div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4">
				<p className="text-[13px] text-muted-foreground">
					{fmt.full(result.rows.length)} {result.rows.length === 1 ? "row" : "rows"} in{" "}
					{Math.max(1, Math.round(result.ms))} ms
					{result.rows.length > SHOWN_ROWS && `, showing the first ${fmt.full(SHOWN_ROWS)}`}
				</p>
				<Button variant="outline" size="sm" onClick={download} disabled={result.columns.length === 0}>
					Download CSV
				</Button>
			</div>
			<div className="mt-3 max-h-[32rem] overflow-auto">
				<table className="w-full text-left text-sm tabular-nums" aria-label="Query result">
					<thead className="sticky top-0 bg-card">
						<tr className="border-b">
							{result.columns.map((c, i) => (
								// biome-ignore lint/suspicious/noArrayIndexKey: a query may return two columns with the same name
								<th key={i} className="whitespace-nowrap px-4 py-2 font-mono font-semibold">
									{c}
								</th>
							))}
						</tr>
					</thead>
					<tbody>
						{shown.map((row, r) => (
							// biome-ignore lint/suspicious/noArrayIndexKey: result rows have no identity of their own
							<tr key={r} className="border-t">
								{row.map((v, i) => (
									// biome-ignore lint/suspicious/noArrayIndexKey: cells are positional
									<td key={i} className="whitespace-nowrap px-4 py-1.5">
										{show(v)}
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
				{result.rows.length === 0 && <p className="px-5 pb-5 text-muted-foreground text-sm">No rows.</p>}
			</div>
		</div>
	);
}

function TableList({ index }: { index: TableIndex }) {
	return (
		<aside aria-label="Tables you can query" className="space-y-2 text-sm">
			<p className="font-medium text-[13px] text-muted-foreground">Tables</p>
			{index.tables.map((t) => (
				<details key={`${t.schema}.${t.name}`} className="rounded-xl border bg-card px-3 py-2">
					<summary className="cursor-pointer font-mono text-[13px]">{t.name}</summary>
					<ul className="mt-2 space-y-0.5 font-mono text-[12px] text-muted-foreground">
						{t.columns.map((c) => (
							<li key={c.name}>
								{c.name} <span className="opacity-70">{c.type.toLowerCase()}</span>
							</li>
						))}
					</ul>
				</details>
			))}
			<p className="pt-1 text-[12px] text-muted-foreground">
				What each table and column means is on the{" "}
				<Link to="/tables" className="underline">
					download page
				</Link>
				.
			</p>
		</aside>
	);
}
