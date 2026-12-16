import type { ErrorComponentProps } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Button } from "#/components/ui/button";
import { isMissingScript, retryPage } from "#/lib/stale-page";

/** Shown when a page can't be displayed (the router's defaultErrorComponent). A script that is missing
 * right after a release is tried again by itself. */
export function PageError({ error }: ErrorComponentProps) {
	const [trying, setTrying] = useState(false);
	useEffect(() => {
		if (isMissingScript(error)) setTrying(retryPage());
	}, [error]);
	return (
		<section role="alert" className="px-6 py-32 text-center">
			<h1 className="text-balance font-medium text-4xl tracking-tight md:text-5xl">
				{trying ? "Loading the page again" : "This page didn't load"}
			</h1>
			<p className="mx-auto mt-4 max-w-md text-muted-foreground leading-relaxed">
				{trying
					? "The site may have just been updated. This takes a few seconds."
					: "The site may have just been updated. Load the page again to get the new version."}
			</p>
			<Button size="lg" className="mt-8 rounded-full px-6" onClick={() => window.location.reload()}>
				Load it again
			</Button>
		</section>
	);
}
