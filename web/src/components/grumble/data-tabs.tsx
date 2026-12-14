import { Link } from "@tanstack/react-router";

/** Switches between the two ways to use the published tables: download them, or query them here. */
export function DataTabs() {
	const tab =
		"rounded-full px-4 py-1.5 font-medium text-sm text-muted-foreground hover:text-foreground aria-[current=page]:bg-foreground aria-[current=page]:text-background";
	return (
		<nav aria-label="Data" className="mt-8 inline-flex gap-1 rounded-full border bg-card p-1">
			<Link to="/tables" className={tab}>
				Download
			</Link>
			<Link to="/sql" className={tab}>
				Query with SQL
			</Link>
		</nav>
	);
}
