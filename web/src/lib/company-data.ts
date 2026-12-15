import { z } from "zod";
import { useJson } from "./use-json";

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
	/** A short written summary by a local AI model (#78), every number checked against the page's; null when
	 * none. Optional: files published before summaries existed don't have it, and the page must still read them. */
	summary: z
		.object({
			text: z.string(),
			/** The last month its numbers cover, such as "November 2026". */
			through: z.string(),
			model: z.string(),
		})
		.nullable()
		.optional(),
});
export type Company = z.infer<typeof Company>;

export const useCompanies = () => useJson("/data/companies/index.json", CompanyIndex);
export const useCompany = (slug: string) =>
	useJson(`/data/companies/${encodeURIComponent(slug)}.json`, Company);
