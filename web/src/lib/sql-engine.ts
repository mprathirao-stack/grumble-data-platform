// The in-browser query engine (#37): DuckDB compiled to WebAssembly, running in a web worker so the
// page stays responsive. It is about 6 MB compressed (35 MB unpacked), over Cloudflare's free-plan
// file limit, so it comes from the jsDelivr CDN, and only when someone opens the SQL page: the
// package's code is imported here dynamically, so no other page loads any of it.

import { ENGINE_TIMEOUT_MS, ENGINE_UNPACKED_BYTES, type Result, setupStatements, withTimeout } from "./sql";
import type { TableIndex } from "./table-data";

export type Engine = { run: (sql: string) => Promise<Result> };
type Progress = (loaded: number, total: number) => void;

let started: Promise<Engine> | null = null;
let worker: Worker | null = null;
let onProgress: Progress = () => {};

/** Download and start the engine once; later calls share it. A failure clears it, so Retry starts over. */
export function startEngine(index: TableIndex, progress: Progress): Promise<Engine> {
	onProgress = progress;
	if (!started) {
		started = withTimeout(
			boot(index),
			ENGINE_TIMEOUT_MS,
			"The query engine took too long to download. Check the connection and try again.",
		).catch((error: unknown) => {
			worker?.terminate();
			worker = null;
			started = null;
			throw error;
		});
	}
	return started;
}

async function boot(index: TableIndex): Promise<Engine> {
	const duckdb = await import("@duckdb/duckdb-wasm");
	const bundle = await duckdb.selectBundle(duckdb.getJsDelivrBundles());
	if (!bundle.mainWorker) throw new Error("This browser can't run the query engine.");
	// a worker script must come from the page's own origin, so a tiny one imports the CDN's
	const script = URL.createObjectURL(
		new Blob([`importScripts(${JSON.stringify(bundle.mainWorker)});`], { type: "text/javascript" }),
	);
	try {
		worker = new Worker(script);
		// a worker whose script can't download only fires an error event; the engine would wait for it
		// until the timeout, so that event fails the start at once
		const broken = new Promise<never>((_, reject) => {
			worker?.addEventListener("error", (e) => {
				e.preventDefault();
				reject(new Error("The query engine couldn't be downloaded. Check the connection and try again."));
			});
		});
		const db = new duckdb.AsyncDuckDB(new duckdb.VoidLogger(), worker);
		const engine = await Promise.race([download(bundle.mainModule), broken]);
		try {
			await Promise.race([db.instantiate(engine, bundle.pthreadWorker), broken]);
		} finally {
			URL.revokeObjectURL(engine);
		}
		// big integers stay exact (shown as text); decimals and huge sums become ordinary numbers
		await db.open({ query: { castDecimalToDouble: true, castTimestampToDate: true } });
		const { files, sql } = setupStatements(index);
		for (const f of files) {
			const url = new URL(f.path, window.location.origin).href;
			await db.registerFileURL(f.name, url, duckdb.DuckDBDataProtocol.HTTP, false);
		}
		const conn = await db.connect();
		for (const statement of sql) await conn.query(statement);
		return {
			run: async (text) => {
				const start = performance.now();
				const table = await conn.query(text);
				const fields = table.schema.fields;
				const dates = fields.map((f) => /^(Date|Timestamp)/.test(String(f.type)));
				const columns = fields.map((f) => f.name);
				const vectors = fields.map((_, i) => table.getChildAt(i));
				const rows: unknown[][] = [];
				for (let r = 0; r < table.numRows; r++) {
					rows.push(
						vectors.map((v, i) => {
							const value: unknown = v?.get(r) ?? null;
							return dates[i] && typeof value === "number" ? new Date(value) : value;
						}),
					);
				}
				return { columns, rows, ms: performance.now() - start };
			},
		};
	} finally {
		URL.revokeObjectURL(script);
	}
}

/**
 * Download the engine's WebAssembly file here rather than in the worker: the worker never reports a
 * failed download (it would wait until the timeout), and here progress can be counted. The browser
 * still caches the file for the next visit. Returns a local URL the worker can read.
 */
async function download(url: string): Promise<string> {
	const response = await fetch(url).catch(() => {
		throw new Error(
			"The query engine couldn't be downloaded: the connection failed. Check it and try again.",
		);
	});
	if (!response.ok || !response.body) {
		throw new Error(
			`The query engine couldn't be downloaded (the server answered ${response.status}). Try again.`,
		);
	}
	// with compression the length header counts compressed bytes, but the body arrives unpacked
	const length = Number(response.headers.get("content-length") ?? 0);
	const total = response.headers.get("content-encoding") || !length ? ENGINE_UNPACKED_BYTES : length;
	const reader = response.body.getReader();
	const chunks: Uint8Array<ArrayBuffer>[] = [];
	let loaded = 0;
	for (;;) {
		const { done, value } = await reader.read();
		if (done) break;
		chunks.push(value);
		loaded += value.byteLength;
		onProgress(loaded, total);
	}
	return URL.createObjectURL(new Blob(chunks, { type: "application/wasm" }));
}
