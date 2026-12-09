import type { CSSProperties, ReactNode } from "react";
import { cn } from "#/lib/utils";

/** The small uppercase label above a heading. */
export function Eyebrow({
	children,
	className,
	style,
}: {
	children: ReactNode;
	className?: string;
	style?: CSSProperties;
}) {
	return (
		<p
			className={cn("font-bold text-[11px] text-brand uppercase tracking-[0.15em]", className)}
			style={style}
		>
			{children}
		</p>
	);
}
