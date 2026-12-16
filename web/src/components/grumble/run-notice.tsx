import { Link } from "@tanstack/react-router";
import { CircleAlert } from "lucide-react";
import { fmt } from "#/lib/format";
import { runNotice } from "#/lib/run-notice";
import { useStatusData } from "#/lib/status-data";

/** Says on the home page that the newest daily run failed or never came. Shows nothing otherwise, also
 * when the run history can't be loaded (docs/prds/155.md). */
export function RunNotice() {
	const state = useStatusData();
	const notice = state.status === "ready" ? runNotice(state.data, Date.now()) : null;
	return (
		// always in the page, so that a screen reader announces the text when it arrives
		<div role="status">
			{notice && (
				<div className="border-b bg-muted/60 px-6 py-3">
					<p className="mx-auto flex max-w-6xl gap-2.5 text-sm leading-relaxed">
						<CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
						<span>
							<span className="font-semibold">
								{notice.kind === "failed" ? "The newest daily update failed." : "The daily update is late."}
							</span>{" "}
							The data here is from the last good one, on {fmt.date(notice.lastGood)}. See the{" "}
							<Link to="/status" className="text-brand underline underline-offset-4">
								status page
							</Link>
							.
						</span>
					</p>
				</div>
			)}
		</div>
	);
}
