import { Link, useRouterState } from "@tanstack/react-router";
import { Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ComingSoonBadge } from "#/components/grumble/coming-soon";
import { ThemeToggle } from "#/components/theme-toggle";
import { Button } from "#/components/ui/button";
import { isCurrent, PAGES } from "#/lib/nav";
import { usePublished } from "#/lib/published";
import { cn } from "#/lib/utils";

export function SiteHeader() {
	const pathname = useRouterState({ select: (s) => s.location.pathname });
	const [open, setOpen] = useState(false);
	const published = usePublished();
	// close the phone menu after moving to another page, and on Escape
	// biome-ignore lint/correctness/useExhaustiveDependencies: runs on each page change by design
	useEffect(() => setOpen(false), [pathname]);
	useEffect(() => {
		if (!open) return;
		const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [open]);

	const links = (className: string) =>
		PAGES.map((p) => {
			const target = "to" in p ? p.to : p.href;
			const current =
				isCurrent(target, pathname) || ("also" in p && p.also.some((other) => isCurrent(other, pathname)));
			const soon = "needs" in p && published[p.needs] === false;
			const label = (
				<>
					{p.label}
					{soon && <ComingSoonBadge className="ml-1.5" />}
				</>
			);
			const props = {
				"aria-current": current ? ("page" as const) : undefined,
				className: cn(className, current ? "text-foreground" : "text-muted-foreground hover:text-foreground"),
			};
			return "to" in p ? (
				<Link key={target} to={p.to} {...props}>
					{label}
				</Link>
			) : (
				<a key={target} href={p.href} {...props}>
					{label}
				</a>
			);
		});

	return (
		<header
			id="top"
			className="sticky top-0 z-50 border-b bg-background/85 backdrop-blur-md supports-[backdrop-filter]:bg-background/70"
		>
			<div className="mx-auto flex max-w-6xl items-center gap-8 px-6 py-3">
				<Link to="/" className="flex shrink-0 items-center gap-2 font-semibold text-lg tracking-tight">
					<img src="/brand/grumble-192.png" alt="" width={32} height={32} className="size-8" />
					Grumble
				</Link>
				<nav aria-label="Pages" className="hidden items-center gap-6 text-sm sm:flex">
					{links("font-medium aria-[current=page]:underline aria-[current=page]:underline-offset-8")}
				</nav>
				<div className="ml-auto flex items-center gap-1">
					<ThemeToggle />
					<Button
						variant="ghost"
						size="icon"
						className="sm:hidden"
						aria-label={open ? "Close the menu" : "Open the menu"}
						aria-expanded={open}
						aria-controls="phone-menu"
						onClick={() => setOpen((o) => !o)}
					>
						{open ? <X className="size-5" /> : <Menu className="size-5" />}
					</Button>
				</div>
			</div>
			{open && (
				<nav id="phone-menu" aria-label="Pages" className="border-t px-6 pt-2 pb-4 sm:hidden">
					<div className="flex flex-col">
						{links("py-2.5 font-medium text-base aria-[current=page]:font-semibold")}
					</div>
				</nav>
			)}
		</header>
	);
}
