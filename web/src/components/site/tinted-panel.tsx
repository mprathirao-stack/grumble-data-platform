import type { CSSProperties, ReactNode } from "react";
import { cn } from "#/lib/utils";

/** One colour per category, written out in full so Tailwind can see every class. */
const ACCENTS = {
	"chart-1": { panel: "border-chart-1/20 bg-chart-1/5", tile: "ring-chart-1/30", text: "text-chart-1" },
	"chart-2": { panel: "border-chart-2/20 bg-chart-2/5", tile: "ring-chart-2/30", text: "text-chart-2" },
	"chart-3": { panel: "border-chart-3/20 bg-chart-3/5", tile: "ring-chart-3/30", text: "text-chart-3" },
	"chart-4": { panel: "border-chart-4/20 bg-chart-4/5", tile: "ring-chart-4/30", text: "text-chart-4" },
	"chart-5": { panel: "border-chart-5/20 bg-chart-5/5", tile: "ring-chart-5/30", text: "text-chart-5" },
} as const;

export type Accent = keyof typeof ACCENTS;

type TintedPanelProps = {
	accent: Accent;
	icon: ReactNode;
	title: string;
	children: ReactNode;
	className?: string;
	style?: CSSProperties;
};

/** A category card: tinted in its accent colour, icon tile, and a faint dot motif off the corner. */
export function TintedPanel({ accent, icon, title, children, className, style }: TintedPanelProps) {
	const colours = ACCENTS[accent];
	return (
		<div
			className={cn(
				"group reveal relative overflow-hidden rounded-3xl border p-7 transition-all hover:-translate-y-0.5 hover:shadow-lg",
				colours.panel,
				className,
			)}
			style={style}
		>
			<DotMotif
				className={cn(
					"absolute -top-7 -right-7 size-32 opacity-15 transition-transform duration-300 group-hover:scale-110",
					colours.text,
				)}
			/>
			<div
				className={cn(
					"flex size-12 items-center justify-center rounded-2xl bg-card ring-1",
					colours.tile,
					colours.text,
				)}
			>
				{icon}
			</div>
			<h3 className="mt-5 font-semibold text-lg tracking-tight">{title}</h3>
			<div className="mt-2 text-muted-foreground text-sm leading-relaxed">{children}</div>
		</div>
	);
}

function DotMotif({ className }: { className?: string }) {
	const dots = [0, 1, 2, 3, 4].flatMap((row) => [0, 1, 2, 3, 4].map((col) => ({ row, col })));
	return (
		<svg aria-hidden="true" className={className} viewBox="0 0 100 100" fill="currentColor">
			{dots.map(({ row, col }) => (
				<circle key={`${row}-${col}`} cx={10 + col * 20} cy={10 + row * 20} r={2.5 + (row + col) * 0.6} />
			))}
		</svg>
	);
}
