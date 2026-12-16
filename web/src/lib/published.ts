import { useEffect, useState } from "react";

// Which optional data files the latest daily run has published. A page whose data isn't there yet is
// badged "Coming soon" in the header; the badge goes away by itself once the file appears.

export const DATA_FILES = {
	companies: "/data/companies/index.json",
	tables: "/data/tables/index.json",
	patterns: "/data/patterns.json",
	dashboard: "/data/dashboard/cube.json",
	reviews: "/data/reviews.json",
} as const;
export type DataFile = keyof typeof DATA_FILES;

/** For each file: true when published, false when missing, absent while still checking. */
export function usePublished() {
	const [found, setFound] = useState<Partial<Record<DataFile, boolean>>>({});
	useEffect(() => {
		let cancelled = false;
		for (const [name, url] of Object.entries(DATA_FILES)) {
			fetch(url, { method: "HEAD" })
				.then((r) => r.ok)
				.catch(() => true) // a network hiccup is not a reason to badge a page
				.then((ok) => {
					if (!cancelled) setFound((f) => ({ ...f, [name]: ok }));
				});
		}
		return () => {
			cancelled = true;
		};
	}, []);
	return found;
}
