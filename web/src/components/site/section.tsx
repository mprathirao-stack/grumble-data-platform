import type { ReactNode } from "react";
import { Eyebrow } from "#/components/site/eyebrow";
import { HowItsDone } from "#/components/site/how-its-done";
import type { CODE } from "#/lib/repo";
import { cn } from "#/lib/utils";

type SectionProps = {
	children: ReactNode;
	/** Alternate "plain" and "muted" down the page to separate sections. */
	tone?: "plain" | "muted";
	id?: string;
	className?: string;
};

/** A full-width page section: hairline top border, generous rhythm, a centred max-w-6xl column. */
export function Section({ children, tone = "plain", id, className }: SectionProps) {
	return (
		<section
			id={id}
			className={cn(
				"relative isolate border-t px-6 py-24 md:py-32",
				tone === "muted" && "bg-muted/40",
				className,
			)}
		>
			<div className="mx-auto max-w-6xl">{children}</div>
		</section>
	);
}

type SectionHeaderProps = {
	eyebrow?: string;
	title: ReactNode;
	lead?: ReactNode;
	/** How the section's numbers are made, after the plain-words lead. */
	how?: ReactNode;
	/** The code behind it (src/lib/repo.ts). */
	code?: keyof typeof CODE;
	align?: "left" | "center";
};

/** Eyebrow → title → lead → how it's done, revealed on scroll. */
export function SectionHeader({ eyebrow, title, lead, how, code, align = "left" }: SectionHeaderProps) {
	return (
		<div className={cn("reveal max-w-3xl", align === "center" && "mx-auto text-center")}>
			{eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}
			<h2 className="mt-3 text-balance font-semibold text-3xl leading-[1.1] tracking-tight md:text-4xl lg:text-5xl">
				{title}
			</h2>
			{lead && <p className="mt-5 text-lg text-muted-foreground leading-relaxed md:text-xl">{lead}</p>}
			{how && <HowItsDone code={code}>{how}</HowItsDone>}
		</div>
	);
}
