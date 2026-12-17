import { createRootRoute, HeadContent, Outlet, ScriptOnce, Scripts } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { PageFeedback } from "#/components/grumble/page-feedback";
import { GitHubIcon } from "#/components/site/github-icon";
import { NotFound } from "#/components/site/not-found";
import { PageLoading } from "#/components/site/page-loading";
import { SiteHeader } from "#/components/site-header";
import { REPO } from "#/lib/repo";
import { SITE_DESCRIPTION, SITE_IMAGE_ALT, SITE_NAME, SITE_URL } from "#/lib/site";
import { stalePageScript } from "#/lib/stale-page";
import { themeScript } from "#/lib/theme";
import appCss from "../styles.css?url";

export const Route = createRootRoute({
	head: () => ({
		meta: [
			{ charSet: "utf-8" },
			{ name: "viewport", content: "width=device-width, initial-scale=1" },
			{ title: "Grumble" },
			{ name: "theme-color", content: "#fefbf7" },
			{ property: "og:type", content: "website" },
			{ property: "og:site_name", content: SITE_NAME },
			{ property: "og:title", content: SITE_NAME },
			{ property: "og:description", content: SITE_DESCRIPTION },
			{ property: "og:url", content: SITE_URL },
			{ property: "og:image", content: `${SITE_URL}/social-preview.png` },
			{ property: "og:image:width", content: "1280" },
			{ property: "og:image:height", content: "640" },
			{ property: "og:image:alt", content: SITE_IMAGE_ALT },
			{ name: "twitter:card", content: "summary_large_image" },
		],
		links: [
			{ rel: "stylesheet", href: appCss },
			{ rel: "icon", href: "/favicon.ico", sizes: "48x48" },
			{ rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
		],
	}),
	shellComponent: RootDocument,
	component: RootLayout,
	notFoundComponent: NotFound,
});

function RootDocument({ children }: { children: ReactNode }) {
	return (
		// suppressHydrationWarning: the theme script may add the `dark` class before React loads
		<html lang="en" suppressHydrationWarning>
			<head>
				{/* Sets light/dark before the page paints; rendered on the server only, then removes itself */}
				<ScriptOnce>{themeScript}</ScriptOnce>
				{/* Loads the page again if its scripts are missing, as they can be right after a release */}
				<ScriptOnce>{stalePageScript}</ScriptOnce>
				<HeadContent />
			</head>
			<body>
				{children}
				<Scripts />
			</body>
		</html>
	);
}

function RootLayout() {
	return (
		<div className="min-h-screen">
			{/* The first thing Tab reaches on every page, and only visible then */}
			<a
				href="#content"
				className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-60 focus:rounded-full focus:bg-brand focus:px-5 focus:py-2.5 focus:font-medium focus:text-brand-foreground focus:text-sm focus:ring-2 focus:ring-brand focus:ring-offset-2 focus:ring-offset-background"
			>
				Skip to content
			</a>
			<SiteHeader />
			<PageLoading />
			{/* Full width: each page sets its own width (the landing spans the page, forms stay narrow). */}
			<main id="content" tabIndex={-1} className="scroll-mt-16 outline-none">
				<Outlet />
			</main>
			<PageFeedback />
			<footer className="border-t px-6 py-8 text-[13px] text-muted-foreground">
				<p className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-2 gap-y-1">
					Grumble is open source under the MIT license.
					<a
						href={REPO}
						className="inline-flex items-center gap-1.5 font-semibold text-foreground underline-offset-4 hover:underline"
					>
						<GitHubIcon className="size-4" /> View the code on GitHub
					</a>
				</p>
			</footer>
		</div>
	);
}
