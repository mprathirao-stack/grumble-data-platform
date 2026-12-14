import { Link } from "@tanstack/react-router";
import { ThemeToggle } from "#/components/theme-toggle";
export function SiteHeader() {
	return (
		<header
			id="top"
			className="sticky top-0 z-50 border-b bg-background/85 backdrop-blur-md supports-[backdrop-filter]:bg-background/70"
		>
			<div className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3">
				<Link to="/" className="flex items-center gap-2 font-semibold text-lg tracking-tight">
					<img src="/brand/grumble-192.png" alt="" width={32} height={32} className="size-8" />
					Grumble
				</Link>
				<nav className="hidden gap-5 text-muted-foreground text-sm sm:flex">
					<a href="/#latest" className="hover:text-foreground">
						Latest
					</a>
					<a href="/#history" className="hover:text-foreground">
						Trends
					</a>
					<a href="/#fair" className="hover:text-foreground">
						Compare
					</a>
					<a href="/#enforcement" className="hover:text-foreground">
						Enforcement
					</a>
					<a href="/companies" className="hover:text-foreground">
						Companies
					</a>
					<a href="/#changes" className="hover:text-foreground">
						Changes
					</a>
					<a href="/#feed" className="hover:text-foreground">
						Daily pull
					</a>
					<a href="/#pipeline" className="hover:text-foreground">
						Pipeline
					</a>
					<Link to="/tables" className="hover:text-foreground">
						Download
					</Link>
					<a href="/data/findings/" className="font-semibold text-brand hover:underline">
						Findings
					</a>
					<Link to="/status" className="hover:text-foreground">
						Status
					</Link>
				</nav>
				<div className="ml-auto flex items-center gap-2">
					<ThemeToggle />
				</div>
			</div>
		</header>
	);
}
