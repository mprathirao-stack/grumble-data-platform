import { useLocation } from "@tanstack/react-router";
import { useState } from "react";
import { MAX_COMMENT } from "#/lib/feedback";
import { cn } from "#/lib/utils";

/** "Was this page useful?" at the foot of every page. Starts again on each page. */
export function PageFeedback() {
	const { pathname } = useLocation();
	return <Form key={pathname} page={pathname} />;
}

type State = "asking" | "sending" | "sent" | { problem: string };

function Form({ page }: { page: string }) {
	const [useful, setUseful] = useState<boolean | null>(null);
	const [comment, setComment] = useState("");
	const [state, setState] = useState<State>("asking");

	async function send() {
		setState("sending");
		try {
			const response = await fetch("/feedback", {
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify({ page, useful, comment }),
				signal: AbortSignal.timeout(15_000),
			});
			if (response.ok) return setState("sent");
			const { message } = (await response.json()) as { message?: string };
			setState({ problem: message ?? "That could not be sent." });
		} catch {
			setState({ problem: "That could not be sent. Please try again." });
		}
	}

	return (
		<section aria-label="Feedback on this page" className="border-t px-6 py-10">
			<div className="mx-auto max-w-6xl">
				{state === "sent" ? (
					<p role="status">Thank you. Your answer was saved.</p>
				) : (
					<form
						onSubmit={(event) => {
							event.preventDefault();
							void send();
						}}
					>
						<fieldset className="flex flex-wrap items-center gap-3">
							<legend className="float-left mr-3 font-medium">Was this page useful?</legend>
							{[true, false].map((value) => (
								<button
									key={String(value)}
									type="button"
									aria-pressed={useful === value}
									onClick={() => setUseful(value)}
									className={cn(
										"rounded-full border bg-card px-4 py-1.5 font-medium text-sm hover:border-foreground",
										useful === value && "border-foreground bg-foreground text-background",
									)}
								>
									{value ? "Yes" : "No"}
								</button>
							))}
						</fieldset>
						{useful !== null && (
							<div className="mt-5 max-w-xl">
								<label htmlFor="feedback-comment" className="font-medium text-sm">
									What was confusing or missing? (optional)
								</label>
								<textarea
									id="feedback-comment"
									value={comment}
									onChange={(event) => setComment(event.target.value)}
									maxLength={MAX_COMMENT}
									rows={3}
									aria-describedby="feedback-note"
									className="mt-2 w-full rounded-2xl border bg-card p-3"
								/>
								<p id="feedback-note" className="mt-1 text-muted-foreground text-sm">
									Please leave out names and contact details. The site keeps your answer, the page and the
									day. A local AI model helps sort the comments.
								</p>
								<button
									type="submit"
									disabled={state === "sending"}
									className="mt-4 rounded-full bg-foreground px-5 py-2 font-medium text-background text-sm disabled:opacity-60"
								>
									{state === "sending" ? "Sending…" : "Send"}
								</button>
							</div>
						)}
						{typeof state === "object" && (
							<p role="alert" className="mt-4 text-destructive">
								{state.problem}
							</p>
						)}
					</form>
				)}
			</div>
		</section>
	);
}
