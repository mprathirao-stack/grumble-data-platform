import { Link } from "@tanstack/react-router";

/** Switches between the weekly review, how well the AI does each job and the approval desk. */
export function ReviewTabs() {
	const tab =
		"whitespace-nowrap rounded-full px-2.5 py-1.5 sm:px-4 font-medium text-sm text-muted-foreground hover:text-foreground aria-[current=page]:bg-foreground aria-[current=page]:text-background";
	return (
		<nav aria-label="Review" className="mt-8 inline-flex gap-1 rounded-full border bg-card p-1">
			<Link to="/reviews" className={tab}>
				Weekly review
			</Link>
			<Link to="/quality" className={tab}>
				AI quality
			</Link>
			<Link to="/desk" className={tab}>
				Approval desk
			</Link>
		</nav>
	);
}
