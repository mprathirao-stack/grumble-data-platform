import type { ReactNode } from "react";

// Small shared pieces for every chart: the card around it, the hover tooltip, and the
// "show the numbers" table view (identity never relies on colour or hover alone).

export function ChartCard({
	title,
	subtitle,
	children,
	table,
}: {
	title: string;
	subtitle?: ReactNode;
	children: ReactNode;
	table: ReactNode;
}) {
	return (
		<figure className="reveal rounded-3xl border bg-card p-6 shadow-sm md:p-7">
			<figcaption>
				<p className="font-semibold text-lg tracking-tight">{title}</p>
				{subtitle && <p className="mt-1 text-[13px] text-muted-foreground">{subtitle}</p>}
			</figcaption>
			<div className="mt-5">{children}</div>
			<details className="mt-4 text-[13px]">
				<summary className="cursor-pointer text-muted-foreground hover:text-foreground">
					Show the numbers<span className="sr-only"> for {title}</span>
				</summary>
				{/* focusable so the table can be scrolled with the keyboard */}
				<section
					aria-label={`The numbers: ${title}`}
					// biome-ignore lint/a11y/noNoninteractiveTabindex: a scrollable region needs a tab stop to be scrolled by keyboard (WCAG 2.1.1)
					tabIndex={0}
					className="mt-3 max-h-64 overflow-auto rounded-xl border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
				>
					{table}
				</section>
			</details>
		</figure>
	);
}

export function Tip({
	label,
	rows,
}: {
	label: string;
	rows: { name: string; value: string; color?: string }[];
}) {
	return (
		<div className="rounded-xl border bg-popover px-3 py-2 text-[13px] shadow-lg">
			<p className="font-semibold">{label}</p>
			{rows.map((r) => (
				<p key={r.name} className="mt-1 flex items-center gap-2 text-muted-foreground">
					{r.color && (
						<span className="size-2 rounded-full" style={{ background: r.color }} aria-hidden="true" />
					)}
					{r.name}
					<span className="ml-auto pl-4 font-semibold text-foreground tabular-nums">{r.value}</span>
				</p>
			))}
		</div>
	);
}

export function NumbersTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
	return (
		<table className="w-full text-left tabular-nums">
			<thead className="sticky top-0 bg-muted">
				<tr>
					{head.map((h) => (
						<th key={h} className="px-3 py-2 font-semibold">
							{h}
						</th>
					))}
				</tr>
			</thead>
			<tbody>
				{rows.map((r) => (
					<tr key={r.join("\u001f")} className="border-t">
						{r.map((c, i) => (
							// biome-ignore lint/suspicious/noArrayIndexKey: columns are fixed per table
							<td key={i} className="px-3 py-1.5">
								{c}
							</td>
						))}
					</tr>
				))}
			</tbody>
		</table>
	);
}
