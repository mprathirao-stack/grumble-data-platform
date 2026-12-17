// The site's navigation in one place: the header and the phone menu list the pages, and the home
// page's "On this page" row lists its sections.

// `needs` names the published file a page shows (src/lib/published.ts): until it
// exists, the link carries a "Coming soon" badge. `also` lists other pages the link counts as current on.
export const PAGES = [
	{ label: "Overview", to: "/" },
	{ label: "Dashboard", to: "/dashboard", needs: "dashboard" },
	{ label: "Complaints", to: "/complaints", needs: "patterns" },
	{ label: "Companies", to: "/companies", needs: "companies" },
	{ label: "Findings", to: "/findings" },
	{ label: "Data", to: "/journey", needs: "journey", also: ["/tables", "/sql"] },
	{ label: "Weekly review", to: "/reviews", needs: "reviews", also: ["/quality", "/desk"] },
	{ label: "Status", to: "/status" },
] as const;

export const SECTIONS = [
	{ id: "about", label: "About" },
	{ id: "latest", label: "Latest days" },
	{ id: "forecast", label: "Forecast" },
	{ id: "history", label: "Trends" },
	{ id: "fair", label: "Compare" },
	{ id: "enforcement", label: "Enforcement" },
	{ id: "changes", label: "Changes" },
	{ id: "feed", label: "Daily pull" },
	{ id: "pipeline", label: "Pipeline" },
] as const;

/** Whether a page link is the page being shown (the overview only on "/", others on their subpages too). */
export function isCurrent(href: string, pathname: string) {
	if (href === "/") return pathname === "/";
	return pathname === href || pathname.startsWith(href.endsWith("/") ? href : `${href}/`);
}
