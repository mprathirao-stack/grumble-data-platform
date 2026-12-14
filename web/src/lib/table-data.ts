import { z } from "zod";
import { useJson } from "./use-json";

// The downloadable tables (#38), written by the pipeline to /data/tables/index.json. This zod schema
// is the source of truth: `bun run contract` writes it to contracts/ for the pipeline to check against.

export const TableIndex = z.object({
	tables: z.array(
		z.object({
			name: z.string(),
			schema: z.string(),
			description: z.string(),
			grain: z.string().nullable(),
			owner: z.string().nullable(),
			freshness: z.string().nullable(),
			rows: z.number(),
			columns: z.array(z.object({ name: z.string(), type: z.string(), description: z.string() })),
			files: z.array(
				z.object({
					format: z.enum(["parquet", "csv"]),
					/** Relative to /data/. A large CSV is gzip-compressed (.csv.gz). */
					path: z.string(),
					bytes: z.number(),
				}),
			),
		}),
	),
	/** Tables too big to host, with how to get them. */
	not_published: z.array(z.object({ name: z.string(), rows: z.number(), reason: z.string() })),
});
export type TableIndex = z.infer<typeof TableIndex>;

export const useTables = () => useJson("/data/tables/index.json", TableIndex);

/** "4.4 MB", "12 KB". */
export function fileSize(bytes: number) {
	if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`;
	return `${Math.max(1, Math.round(bytes / 1000))} KB`;
}
