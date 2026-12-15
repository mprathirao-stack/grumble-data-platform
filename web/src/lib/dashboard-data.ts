import { z } from "zod";
import { useJson } from "./use-json";

// The dashboard's data (#58), written by the pipeline from the semantic layer to
// /data/dashboard/cube.json: for each year, product family, state and company, the counts behind the
// site's metrics. This zod schema is the source of truth for the data contract (`bun run contract`).

const Dimension = z.object({ values: z.array(z.string()), codes: z.array(z.number().int().nonnegative()) });
const Counts = z.array(z.number().int().nonnegative());

export const DIMENSIONS = ["year", "product_family", "state", "company"] as const;
export type DimensionName = (typeof DIMENSIONS)[number];

export const Cube = z
	.object({
		dimensions: z.object({
			year: Dimension,
			product_family: Dimension,
			state: Dimension,
			company: Dimension,
		}),
		counts: z.object({
			complaints: Counts,
			responses_count: Counts,
			timely_responses_count: Counts,
			credit_bureau_complaints: Counts,
		}),
		top_companies: z.number(),
	})
	.superRefine((cube, ctx) => {
		const n = cube.counts.complaints.length;
		const columns = [...Object.values(cube.counts), ...DIMENSIONS.map((d) => cube.dimensions[d].codes)];
		if (columns.some((c) => c.length !== n))
			ctx.addIssue({ code: "custom", message: "columns differ in length" });
		for (const d of DIMENSIONS) {
			const { values, codes } = cube.dimensions[d];
			if (codes.some((c) => c >= values.length))
				ctx.addIssue({ code: "custom", message: `a ${d} code is out of range` });
		}
	});
export type Cube = z.infer<typeof Cube>;

export const useCube = () => useJson("/data/dashboard/cube.json", Cube);

/** What is selected: a year range, and at most one value of each other dimension (absent = all). */
export type Filters = {
	from?: string;
	to?: string;
	product_family?: string;
	state?: string;
	company?: string;
};

export type Totals = { complaints: number; responses: number; timely: number; bureaus: number };

const empty = (): Totals => ({ complaints: 0, responses: 0, timely: 0, bureaus: 0 });

/** A row matches when every filter but `ignore` lets it through. A value the data doesn't have (from
 * an old shared link) matches nothing, rather than being quietly dropped. */
function matcher(cube: Cube, filters: Filters, ignore?: DimensionName) {
	// null: no filter on this dimension; -1: a value the data doesn't have
	const code = (d: Exclude<DimensionName, "year">) => {
		const value = filters[d];
		return value === undefined || ignore === d ? null : cube.dimensions[d].values.indexOf(value);
	};
	const wanted = { product_family: code("product_family"), state: code("state"), company: code("company") };
	const years = cube.dimensions.year.values;
	const from = filters.from ?? years[0] ?? "";
	const to = filters.to ?? years.at(-1) ?? "";
	const inRange = years.map((y) => ignore === "year" || (y >= from && y <= to));
	const { product_family: p, state: s, company: c, year } = cube.dimensions;
	return (i: number) =>
		inRange[year.codes[i] ?? 0] === true &&
		(wanted.product_family === null || p.codes[i] === wanted.product_family) &&
		(wanted.state === null || s.codes[i] === wanted.state) &&
		(wanted.company === null || c.codes[i] === wanted.company);
}

function add(t: Totals, cube: Cube, i: number) {
	t.complaints += cube.counts.complaints[i] ?? 0;
	t.responses += cube.counts.responses_count[i] ?? 0;
	t.timely += cube.counts.timely_responses_count[i] ?? 0;
	t.bureaus += cube.counts.credit_bureau_complaints[i] ?? 0;
}

/** The counts for everything selected. */
export function totals(cube: Cube, filters: Filters): Totals {
	const match = matcher(cube, filters);
	const t = empty();
	for (let i = 0; i < cube.counts.complaints.length; i++) if (match(i)) add(t, cube, i);
	return t;
}

/** The counts per value of one dimension, under every other filter (so the breakdown shows the
 * dimension's own choices), biggest first; years stay in order. */
export function breakdown(
	cube: Cube,
	filters: Filters,
	by: DimensionName,
): { value: string; totals: Totals }[] {
	const match = matcher(cube, filters, by);
	const { values, codes } = cube.dimensions[by];
	const out = values.map(() => empty());
	for (let i = 0; i < codes.length; i++) {
		const t = out[codes[i] ?? 0];
		if (t && match(i)) add(t, cube, i);
	}
	const rows = values
		.map((value, j) => ({ value, totals: out[j] ?? empty() }))
		.filter((r) => r.totals.complaints > 0);
	return by === "year" ? rows : rows.sort((a, b) => b.totals.complaints - a.totals.complaints);
}

/** Rates from summed counts; null when there is nothing to divide by. */
export const timelyRate = (t: Totals) => (t.responses > 0 ? t.timely / t.responses : null);
export const bureauShare = (t: Totals) => (t.complaints > 0 ? t.bureaus / t.complaints : null);
