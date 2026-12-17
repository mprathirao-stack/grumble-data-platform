import { Link } from "@tanstack/react-router";

/** Switches between the ways to look at the data: follow it from raw to finished, download it, or query it here. */
export function DataTabs() {
	const tab =
		"whitespace-nowrap rounded-full px-2.5 py-1.5 sm:px-4 font-medium text-sm text-muted-foreground hover:text-foreground aria-[current=page]:bg-foreground aria-[current=page]:text-background";
	return (
		<nav aria-label="Data" className="mt-8 inline-flex gap-1 rounded-full border bg-card p-1">
			<Link to="/journey" className={tab}>
				Raw to finished
			</Link>
			<Link to="/tables" className={tab}>
				Download
			</Link>
			<Link to="/sql" className={tab}>
				Query with SQL
			</Link>
		</nav>
	);
}
