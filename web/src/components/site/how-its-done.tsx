import type { ReactNode } from "react";

/** The technical side of a page or section, set apart from its plain-words introduction. */
export function HowItsDone({ children }: { children: ReactNode }) {
	return (
		<p className="mt-5 border-brand/40 border-l-2 pl-4 text-[15px] text-muted-foreground leading-relaxed">
			<span className="font-semibold text-foreground">How it's done: </span>
			{children}
		</p>
	);
}
