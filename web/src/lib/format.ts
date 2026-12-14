const full = new Intl.NumberFormat("en-US");
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const pct = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 });

export const fmt = {
	full: (n: number) => full.format(n),
	compact: (n: number) => compact.format(n),
	pct: (n: number) => pct.format(n),
	/** "Dec 9, 2026" from an ISO date or timestamp, read as UTC so the day never shifts. */
	date: (iso: string) =>
		new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso).toLocaleDateString("en-US", {
			month: "short",
			day: "numeric",
			year: "numeric",
			timeZone: "UTC",
		}),
	shortDay: (iso: string) =>
		new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", {
			month: "short",
			day: "numeric",
			timeZone: "UTC",
		}),
	year: (iso: string) => iso.slice(0, 4),
	/** "6.5 GB", "170 MB": decimal units, as disks are sold. */
	bytes: (n: number) =>
		n >= 1e9
			? `${(n / 1e9).toFixed(1)} GB`
			: n >= 1e6
				? `${Math.round(n / 1e6)} MB`
				: `${Math.round(n / 1e3)} kB`,
};
