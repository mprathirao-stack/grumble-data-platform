import { expect, test } from "bun:test";
import { ENGINE_UNPACKED_BYTES, percent, setupStatements, show, toCsv, withTimeout } from "./sql";
import type { TableIndex } from "./table-data";

const index: TableIndex = {
	tables: [
		{
			name: "dim_company",
			schema: "gold",
			description: "",
			grain: null,
			owner: null,
			freshness: null,
			rows: 2,
			columns: [],
			files: [
				{ format: "parquet", path: "tables/gold.dim_company.parquet", bytes: 10 },
				{ format: "csv", path: "tables/gold.dim_company.csv", bytes: 10 },
			],
		},
		{
			name: "us_states",
			schema: "reference",
			description: "",
			grain: null,
			owner: null,
			freshness: null,
			rows: 52,
			columns: [],
			files: [{ format: "parquet", path: "tables/reference.us_states.parquet", bytes: 10 }],
		},
	],
	not_published: [],
};

test("every table with a Parquet file becomes a view, reachable by its bare name", () => {
	const { files, sql } = setupStatements(index);
	expect(files).toEqual([
		{ name: "gold.dim_company.parquet", path: "/data/tables/gold.dim_company.parquet" },
		{ name: "reference.us_states.parquet", path: "/data/tables/reference.us_states.parquet" },
	]);
	expect(sql).toEqual([
		'create schema if not exists "gold"',
		'create schema if not exists "reference"',
		`create or replace view "gold"."dim_company" as select * from read_parquet('gold.dim_company.parquet')`,
		`create or replace view "reference"."us_states" as select * from read_parquet('reference.us_states.parquet')`,
		"set search_path = 'gold,reference'",
	]);
});

test("values are shown plainly", () => {
	expect(show(null)).toBe("–");
	expect(show(12345678901234567890n)).toBe("12345678901234567890");
	expect(show(0.1 + 0.2)).toBe("0.3");
	expect(show(new Date("2026-12-01T00:00:00Z"))).toBe("2026-12-01");
	expect(show(new Date("2026-12-01T13:45:00Z"))).toBe("2026-12-01T13:45:00");
	expect(show({ a: 1n })).toBe('{"a":"1"}');
});

test("the CSV quotes what needs quoting and leaves nulls empty", () => {
	const csv = toCsv({
		columns: ["name", "n"],
		rows: [
			["Ada, Inc.", 1],
			['Rex "R"', null],
		],
		ms: 0,
	});
	expect(csv).toBe('name,n\r\n"Ada, Inc.",1\r\n"Rex ""R""",\r\n');
});

test("a slow promise is cut off with the given message", async () => {
	const never = new Promise<number>(() => {});
	await expect(withTimeout(never, 10, "too slow")).rejects.toThrow("too slow");
	expect(await withTimeout(Promise.resolve(1), 10, "too slow")).toBe(1);
});

test("progress is a whole percentage that waits at 99 for the engine to start", () => {
	expect(percent(0, 0)).toBe(0);
	expect(percent(1, 3)).toBe(33);
	expect(percent(10, 10)).toBe(99);
	expect(percent(12, 10)).toBe(99); // an unpacked size estimate can be passed
});

test("the unpacked engine size matches the installed version (update it with the package)", () => {
	const wasm = new URL("../../node_modules/@duckdb/duckdb-wasm/dist/duckdb-eh.wasm", import.meta.url);
	expect(Bun.file(wasm).size).toBe(ENGINE_UNPACKED_BYTES);
});
