import type { StatusData } from "./status-data";

// Whether the home page has to say that its data is older than it should be (docs/prds/155.md).

export type RunNotice = { kind: "failed" | "late"; lastGood: string };

const HOUR = 3_600_000;

/** Null when the newest run succeeded and is recent enough. The age is worked out from `now`, not read
 * from the file: when a run never starts, nobody rewrites the file, so its own count stands still. */
export function runNotice(status: StatusData, now: number): RunNotice | null {
	const { last_success_at: lastGood, target_hours } = status.objectives.freshness;
	if (!lastGood) return null;
	if (status.runs[0]?.status === "failed") return { kind: "failed", lastGood };
	return now - Date.parse(lastGood) > target_hours * HOUR ? { kind: "late", lastGood } : null;
}
