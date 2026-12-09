import { Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";
import { Backdrop } from "#/components/site/backdrop";
import { Eyebrow } from "#/components/site/eyebrow";
import { Button } from "#/components/ui/button";

/** The page for an address that doesn't exist (the router's notFoundComponent). */
export function NotFound() {
	return (
		<section className="relative isolate overflow-hidden px-6 py-32 text-center">
			<Backdrop variant="grid" />
			<Eyebrow>Error 404</Eyebrow>
			<h1 className="mt-4 text-balance font-medium text-4xl tracking-tight md:text-5xl">
				This page doesn't exist
			</h1>
			<p className="mx-auto mt-4 max-w-md text-muted-foreground leading-relaxed">
				The address may be mistyped, or the page may have moved.
			</p>
			<Button asChild size="lg" className="mt-8 rounded-full px-6 font-semibold">
				<Link to="/">
					<ArrowLeft />
					Back to the home page
				</Link>
			</Button>
		</section>
	);
}
