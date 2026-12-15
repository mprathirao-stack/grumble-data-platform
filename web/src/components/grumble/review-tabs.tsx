import { Link } from "@tanstack/react-router";

/** Switches between the weekly review and how the AI features score. */
export function ReviewTabs() {
	const tab =
		"rounded-full px-4 py-1.5 font-medium text-sm text-muted-foreground hover:text-foreground aria-[current=page]:bg-foreground aria-[current=page]:text-background";
	return (
		<nav aria-label="Review" className="mt-8 inline-flex gap-1 rounded-full border bg-card p-1">
			<Link to="/reviews" className={tab}>
				Weekly review
			</Link>
			<Link to="/quality" className={tab}>
				AI quality
			</Link>
		</nav>
	);
}
