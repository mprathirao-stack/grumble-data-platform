import { expect, test } from "bun:test";
import { columnsIn, schemaOf } from "./sql-suggest";
import type { TableIndex } from "./table-data";

const table = (schema: string, name: string, columns: string[]): TableIndex["tables"][number] => ({
	schema,
	name,
	description: `About ${name}`,
	grain: null,
	owner: null,
	freshness: null,
	rows: 1,
	columns: columns.map((c) => ({ name: c, type: "BIGINT", description: "" })),
	files: [],
});
const index: TableIndex = {
	tables: [
		table("gold", "dim_company", ["company_key", "company_name"]),
		table("gold", "agg_company_month", ["company_key", "complaints"]),
		table("reference", "us_states", ["state"]),
	],
	not_published: [],
};

test("a table is found by its own name and under its schema", () => {
	const schema = schemaOf(index);
	expect(Object.keys(schema)).toEqual(["gold", "reference", "dim_company", "agg_company_month", "us_states"]);
	expect(Object.keys(schema.gold ?? {})).toEqual(["dim_company", "agg_company_month"]);
	expect(schema.us_states).toMatchObject({
		self: { label: "us_states", info: "About us_states" },
		children: [{ label: "state", detail: "bigint" }],
	});
});

test("columns come from the tables the query names, each one once", () => {
	const labels = (query: string) => columnsIn(query, index).map((c) => c.label);
	expect(labels("select ")).toEqual([]);
	expect(labels("select  from gold.DIM_COMPANY c join agg_company_month m")).toEqual([
		"company_key",
		"company_name",
		"complaints",
	]);
	expect(labels("select * from my_dim_company")).toEqual([]);
});
