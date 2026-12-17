import type { ReactNode } from "react";
import { Eyebrow } from "#/components/site/eyebrow";
import { HowItsDone } from "#/components/site/how-its-done";

/** The top of a page: what it shows and why in plain words, then how it's done for those who want it. */
export function PageHeader({
	eyebrow,
	title,
	lead,
	how,
	children,
}: {
	eyebrow: string;
	title: string;
	lead: ReactNode;
	how?: ReactNode;
	/** Tabs to related pages. */
	children?: ReactNode;
}) {
	return (
		<div className="max-w-3xl">
			<Eyebrow>{eyebrow}</Eyebrow>
			<h1 className="mt-3 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl">
				{title}
			</h1>
			<p className="mt-5 text-lg text-muted-foreground leading-relaxed">{lead}</p>
			{how && <HowItsDone>{how}</HowItsDone>}
			{children}
		</div>
	);
}
