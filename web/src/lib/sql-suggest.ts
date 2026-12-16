// What the SQL editor can suggest, from the list of published tables. The editor itself is in
// sql-editor.ts.

import type { TableIndex } from "./table-data";

type Suggestion = { label: string; type: string; detail?: string; info?: string; boost?: number };
type Columns = { self: Suggestion; children: Suggestion[] };
type Table = TableIndex["tables"][number];

const columns = (t: Table): Suggestion[] =>
	t.columns.map((c) => ({
		label: c.name,
		type: "property",
		detail: c.type.toLowerCase(),
		...(c.description && { info: c.description }),
	}));

/** Every table by its own name and under its schema, with its columns: `dim_company`, `gold.dim_company`. */
export function schemaOf(index: TableIndex): Record<string, Columns | Record<string, Columns>> {
	const bare: Record<string, Columns> = {};
	const schemas: Record<string, Record<string, Columns>> = {};
	for (const t of index.tables) {
		const self = { label: t.name, type: "class", detail: "table", info: t.description };
		const table = { self, children: columns(t) };
		bare[t.name] = table;
		schemas[t.schema] = { ...schemas[t.schema], [t.name]: table };
	}
	return { ...schemas, ...bare };
}

/** The columns of the tables a query names, so they can be written without the table in front. A column
 * that several of them have is listed once. */
export function columnsIn(query: string, index: TableIndex): Suggestion[] {
	const words = new Set(query.toLowerCase().match(/\w+/g));
	const found = new Map<string, Suggestion>();
	for (const t of index.tables)
		if (words.has(t.name.toLowerCase()))
			for (const c of columns(t)) if (!found.has(c.label)) found.set(c.label, { ...c, boost: 2 });
	return [...found.values()];
}
