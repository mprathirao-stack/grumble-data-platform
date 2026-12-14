import type { ReactNode } from "react";
import { cn } from "#/lib/utils";

/** A small "Coming soon" pill, for a page or section whose data has not been published yet. */
export function ComingSoonBadge({ className }: { className?: string }) {
	return (
		<span
			className={cn(
				"inline-flex shrink-0 items-center rounded-full border border-brand/40 bg-brand/10 px-2 py-0.5 font-semibold text-[11px] text-brand leading-none",
				className,
			)}
		>
			Coming soon
		</span>
	);
}

/** The empty state for data that is built but not yet published: the badge and when it arrives. */
export function NotYet({ children }: { children: ReactNode }) {
	return (
		<div role="status" className="flex flex-wrap items-center gap-3 rounded-3xl border bg-card p-6">
			<ComingSoonBadge />
			<p className="text-muted-foreground">{children}</p>
		</div>
	);
}
