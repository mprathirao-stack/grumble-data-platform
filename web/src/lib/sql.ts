// Pure helpers for the in-browser SQL page (#37): the SQL that exposes each published Parquet file
// as a table, example queries, how values are shown, and the result as CSV. The engine itself is
// in sql-engine.ts.

import type { TableIndex } from "./table-data";

/** About how much the browser downloads for the engine (compressed), for the loading message. */
export const ENGINE_MB = 6.4;
/** The engine file's size once unpacked (duckdb-eh.wasm in the pinned version), for the progress bar
 * when the download is compressed and its length header can't be used. */
export const ENGINE_UNPACKED_BYTES = 35_913_747;

/** Download progress as a whole percentage, held at 99 until the engine has started. */
export function percent(loaded: number, total: number): number {
	return total > 0 ? Math.min(99, Math.floor((loaded / total) * 100)) : 0;
}
/** How long the engine may take to download and start before the page gives up and offers Retry. */
export const ENGINE_TIMEOUT_MS = 90_000;
/** Rows shown on the page; the CSV download has them all. */
export const SHOWN_ROWS = 500;

export type Result = { columns: string[]; rows: unknown[][]; ms: number };

/** The statements that make every published table queryable as schema.name (and by bare name). */
export function setupStatements(index: TableIndex): {
	files: { name: string; path: string }[];
	sql: string[];
} {
	const schemas = [...new Set(index.tables.map((t) => t.schema))];
	const files = index.tables.flatMap((t) => {
		const parquet = t.files.find((f) => f.format === "parquet");
		return parquet
			? [{ name: `${t.schema}.${t.name}.parquet`, path: `/data/${parquet.path}`, table: t }]
			: [];
	});
	return {
		files: files.map(({ name, path }) => ({ name, path })),
		sql: [
			...schemas.map((s) => `create schema if not exists ${ident(s)}`),
			...files.map(
				({ name, table }) =>
					`create or replace view ${ident(table.schema)}.${ident(table.name)} as select * from read_parquet(${literal(name)})`,
			),
			`set search_path = ${literal(schemas.join(","))}`,
		],
	};
}

const ident = (name: string) => `"${name.replaceAll('"', '""')}"`;
const literal = (text: string) => `'${text.replaceAll("'", "''")}'`;

export const EXAMPLES = [
	{
		label: "Complaints per year",
		sql: `select year(month_start) as year, sum(complaints) as complaints
from agg_monthly_by_family
group by year
order by year`,
	},
	{
		label: "Companies with the most complaints in 2025",
		sql: `select c.company_name, sum(m.complaints) as complaints
from agg_company_month m
join dim_company c using (company_key)
where year(m.month_start) = 2025
group by c.company_name
order by complaints desc
limit 20`,
	},
	{
		label: "States per 100,000 people",
		sql: `select state_name, population, complaints_not_bureaus, round(per_100k_not_bureaus) as per_100k
from agg_state_year
where year = (select max(year) from agg_state_year)
order by per_100k desc`,
	},
	{
		label: "Enforcement penalties by year",
		sql: `select year(filed_on) as year, count(*) as actions,
  round(sum(civil_penalty_usd) / 1e6, 1) as penalties_millions
from fct_enforcement_actions
where filed_on is not null
group by year
order by year desc`,
	},
] as const;

/** A value as the results table shows it. */
export function show(value: unknown): string {
	if (value === null || value === undefined) return "–";
	if (value instanceof Date)
		return value.toISOString().slice(0, value.getUTCHours() || value.getUTCMinutes() ? 19 : 10);
	if (typeof value === "number")
		return Number.isInteger(value) ? String(value) : String(Number(value.toPrecision(12)));
	if (typeof value === "bigint" || typeof value === "boolean" || typeof value === "string")
		return String(value);
	return JSON.stringify(value, (_, v) => (typeof v === "bigint" ? v.toString() : v));
}

/** The whole result as CSV (RFC 4180: fields with a comma, quote or line break are quoted). */
export function toCsv(result: Result): string {
	const field = (v: unknown) => {
		const text = v === null || v === undefined ? "" : show(v);
		return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
	};
	return `${[result.columns, ...result.rows].map((row) => row.map(field).join(",")).join("\r\n")}\r\n`;
}

/** Rejects with `message` if `promise` hasn't settled within `ms`. */
export function withTimeout<T>(promise: Promise<T>, ms: number, message: string): Promise<T> {
	let timer: ReturnType<typeof setTimeout> | undefined;
	const timeout = new Promise<never>((_, reject) => {
		timer = setTimeout(() => reject(new Error(message)), ms);
	});
	return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}
