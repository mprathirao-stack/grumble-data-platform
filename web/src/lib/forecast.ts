import type { SiteData } from "./site-data";

export type Forecast = NonNullable<SiteData["forecast"]>;

export type Point = {
	date: string;
	complete?: number;
	filling?: number;
	forecast?: number;
	range?: [number, number];
};

/** The recent counts, final and still filling, and the forecast with its range, by day. */
export function points(f: Forecast): Point[] {
	const byDate = new Map<string, Point>();
	const at = (date: string) => {
		const p = byDate.get(date) ?? { date };
		byDate.set(date, p);
		return p;
	};
	for (const r of f.recent) {
		if (r.complete) at(r.date).complete = r.complaints;
		else at(r.date).filling = r.complaints;
	}
	// the dashed line starts where the solid one ends, so they join
	const lastComplete = f.recent.filter((r) => r.complete).at(-1);
	if (lastComplete) at(lastComplete.date).filling = lastComplete.complaints;
	for (const p of f.forecast) {
		const point = at(p.date);
		point.forecast = p.complaints;
		point.range = [p.low, p.high];
	}
	return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
}
