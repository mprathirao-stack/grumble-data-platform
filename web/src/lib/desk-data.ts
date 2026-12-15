import { z } from "zod";
import { useJson } from "./use-json";

// How many drafts wait for a person or were decided on (#129), written by the pipeline to
// /data/desk.json. Totals only: titles, texts and reasons stay on the maintainer's machine.

const count = z.number().int().nonnegative();

export const Desk = z.object({
	kinds: z.array(
		z.object({
			kind: z.enum(["incident", "prd", "issue", "change"]),
			label: z.string(),
			waiting: count,
			approved: count,
			changed: count,
			sent_back: count,
		}),
	),
});
export type Desk = z.infer<typeof Desk>;

export const useDesk = () => useJson("/data/desk.json", Desk);
