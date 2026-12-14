import { ComingSoonBadge } from "#/components/grumble/coming-soon";
import { SECTIONS } from "#/lib/nav";

/** The home page's sections, as a row of links under the first screen (it scrolls sideways on a phone). */
export function SectionNav({ notYet }: { notYet: ReadonlySet<string> }) {
	return (
		<nav aria-label="On this page" className="border-t px-6 py-4">
			<div className="mx-auto flex max-w-6xl items-center gap-2 overflow-x-auto text-sm">
				<span className="shrink-0 pr-2 font-semibold text-[13px] text-muted-foreground">On this page</span>
				{SECTIONS.map((s) => (
					<a
						key={s.id}
						href={`#${s.id}`}
						className="inline-flex shrink-0 items-center gap-1.5 rounded-full border bg-background px-3.5 py-1.5 font-medium hover:bg-muted"
					>
						{s.label}
						{notYet.has(s.id) && <ComingSoonBadge />}
					</a>
				))}
			</div>
		</nav>
	);
}
