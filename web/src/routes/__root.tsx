import { createRootRoute, HeadContent, Outlet, ScriptOnce, Scripts } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { NotFound } from "#/components/site/not-found";
import { SiteHeader } from "#/components/site-header";
import { themeScript } from "#/lib/theme";
import appCss from "../styles.css?url";

export const Route = createRootRoute({
	head: () => ({
		meta: [
			{ charSet: "utf-8" },
			{ name: "viewport", content: "width=device-width, initial-scale=1" },
			{ title: "Grumble" },
			{ name: "theme-color", content: "#fefbf7" },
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
			<SiteHeader />
			{/* Full width: each page sets its own width (the landing spans the page, forms stay narrow). */}
			<main>
				<Outlet />
			</main>
		</div>
	);
}
