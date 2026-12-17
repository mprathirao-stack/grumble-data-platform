import { useRouter, useRouterState } from "@tanstack/react-router";
import { LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "#/components/ui/button";
import { PAGES } from "#/lib/nav";

const SHOW_AFTER = 250; // ms: a quick page change needs no notice
const SLOW_AFTER = 8000;

/** Says that the next page is on its way. A page's code is fetched when its link is used, and until
 * it arrives the old page stays: on a slow connection the link would seem dead. */
export function PageLoading() {
	useFetchedAhead();
	const loading = useRouterState({ select: (s) => s.isLoading });
	const [notice, setNotice] = useState<"none" | "loading" | "slow">("none");
	useEffect(() => {
		if (!loading) return setNotice("none");
		const show = setTimeout(() => setNotice("loading"), SHOW_AFTER);
		const slow = setTimeout(() => setNotice("slow"), SLOW_AFTER);
		return () => {
			clearTimeout(show);
			clearTimeout(slow);
		};
	}, [loading]);
	return (
		// always on the page, so a screen reader hears the notice when it appears
		<div
			aria-live="polite"
			className="pointer-events-none fixed inset-x-0 top-20 z-50 flex justify-center px-4"
		>
			{notice !== "none" && (
				<div className="pointer-events-auto flex items-center gap-3 rounded-full border bg-background px-5 py-2.5 text-sm shadow-lg">
					<LoaderCircle className="size-4 text-brand motion-safe:animate-spin" aria-hidden="true" />
					{notice === "slow" ? "This page is taking a while." : "Loading the page…"}
					{notice === "slow" && (
						// the address is already the new page's, so this opens it from the start
						<Button size="sm" variant="outline" onClick={() => window.location.reload()}>
							Try again
						</Button>
					)}
				</div>
			)}
		</div>
	);
}

/** Fetches the code of the menu's pages once this page has settled, so that their links open at once.
 * Skipped when the visitor's browser asks sites to save data. */
function useFetchedAhead() {
	const router = useRouter();
	useEffect(() => {
		const { connection } = navigator as Navigator & { connection?: { saveData?: boolean } };
		if (connection?.saveData) return;
		const timer = setTimeout(async () => {
			// one at a time, to leave room for what the reader is waiting for; a failure is only a lost head start
			for (const page of PAGES) await router.preloadRoute({ to: page.to }).catch(() => undefined);
		}, 1500);
		return () => clearTimeout(timer);
	}, [router]);
}
