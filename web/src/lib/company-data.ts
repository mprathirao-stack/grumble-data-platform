import { useEffect, useState } from "react";
import { z } from "zod";

// The company pages' data (#53), written by the pipeline into /data/companies/. These zod schemas are
// the source of truth: `bun run contract` writes them to contracts/ for the pipeline to check against.

export const CompanyIndex = z.object({
	companies: z.array(
		z.object({
			slug: z.string(),
			name: z.string(),
			complaints: z.number(),
			actions: z.number(),
			last_action: z.string().nullable(),
		}),
	),
});
export type CompanyIndex = z.infer<typeof CompanyIndex>;

export const Company = z.object({
	slug: z.string(),
	name: z.string(),
	other_names: z.array(z.string()),
	complaints: z.number(),
	months: z.array(
		z.object({
			month: z.string(),
			complaints: z.number(),
			/** The company's share of all complaints that month. */
			share: z.number(),
			/** Share of responses given on time; null when no complaint that month had a response yet. */
			timely: z.number().nullable(),
		}),
	),
	actions: z.array(
		z.object({
			id: z.string(),
			title: z.string(),
			filed_on: z.string().nullable(),
			url: z.string(),
			civil_penalty_usd: z.number().nullable(),
			redress_usd: z.number().nullable(),
		}),
	),
});
export type Company = z.infer<typeof Company>;

type State<T> =
	| { status: "loading" }
	| { status: "missing" }
	| { status: "error"; message: string }
	| { status: "ready"; data: T };

/** Fetch a published JSON file and check it against its schema. A 404 is "missing", not an error. */
function useJson<T>(url: string, schema: z.ZodType<T>): State<T> {
	const [state, setState] = useState<State<T>>({ status: "loading" });
	useEffect(() => {
		let cancelled = false;
		setState({ status: "loading" });
		fetch(url)
			.then(async (r) => {
				if (r.status === 404) return { status: "missing" } as const;
				if (!r.ok) throw new Error(`HTTP ${r.status}`);
				const parsed = schema.safeParse(await r.json());
				return parsed.success
					? ({ status: "ready", data: parsed.data } as const)
					: ({
							status: "error",
							message: "The published data doesn't match what this page expects.",
						} as const);
			})
			.then((next) => {
				if (!cancelled) setState(next);
			})
			.catch((e: unknown) => {
				if (!cancelled) setState({ status: "error", message: e instanceof Error ? e.message : String(e) });
			});
		return () => {
			cancelled = true;
		};
	}, [url, schema]);
	return state;
}

export const useCompanies = () => useJson("/data/companies/index.json", CompanyIndex);
export const useCompany = (slug: string) =>
	useJson(`/data/companies/${encodeURIComponent(slug)}.json`, Company);
