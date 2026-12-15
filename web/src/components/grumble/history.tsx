import { Archive, Download } from "lucide-react";
import { useState } from "react";
import { fmt } from "#/lib/format";
import { stagger } from "#/lib/motion";
import type { SiteData } from "#/lib/site-data";
import { ChartCard, NumbersTable } from "./chart-bits";

type History = SiteData["history"];

/**
 * What changes after a complaint is published: the stored snapshots, then for a chosen pair of
 * consecutive snapshots, how many complaints were added, changed or removed, and the most common
 * moves in the company's response.
 */
export function HistorySection({ history }: { history: History }) {
	const pairs = history.changes;
	const [selected, setSelected] = useState(pairs.length - 1);
	const pair = pairs[selected];
	return (
		<div className="space-y-5">
			<Timeline snapshots={history.snapshots} />
			{!pair ? (
				<p className="reveal rounded-3xl border bg-card p-7 text-muted-foreground">
					Only one copy of the bulk file is stored so far. Changes appear here after the next copy.
				</p>
			) : (
				<>
					{pairs.length > 1 && <PairPicker pairs={pairs} selected={selected} onSelect={setSelected} />}
					<PairDetail
						pair={pair}
						transitions={history.transitions.filter((t) => t.to_snapshot === pair.to_snapshot)}
					/>
				</>
			)}
		</div>
	);
}

// Copies are taken daily since #32, so the list shows only the newest few.
const SHOWN_COPIES = 8;

/** The copies the timeline shows: the newest SHOWN_COPIES, oldest first. */
export function shownCopies(snapshots: History["snapshots"]): History["snapshots"] {
	return snapshots.slice(-SHOWN_COPIES);
}

// Past this many pairs the picker is a drop-down rather than a row of buttons.
const PAIR_BUTTONS = 6;

function Timeline({ snapshots }: { snapshots: History["snapshots"] }) {
	const shown = shownCopies(snapshots);
	return (
		<div className="space-y-3">
			<ol className="reveal grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Stored snapshots">
				{shown.map((s, i) => {
					const archived = s.source === "internet-archive";
					const Icon = archived ? Archive : Download;
					return (
						<li
							key={s.snapshot_date}
							className="reveal flex items-center gap-3 rounded-2xl border bg-card px-4 py-3 shadow-sm"
							style={stagger(i, 45)}
						>
							<span className="grid size-8 place-items-center rounded-full bg-brand/10 text-brand">
								<Icon className="size-4" strokeWidth={1.75} aria-hidden="true" />
							</span>
							<span>
								<span className="block font-semibold text-sm">{fmt.date(s.snapshot_date)}</span>
								<span className="block text-[12px] text-muted-foreground">
									{fmt.full(s.complaints)} complaints ·{" "}
									{archived ? "Internet Archive copy" : "downloaded from the CFPB"}
								</span>
							</span>
						</li>
					);
				})}
			</ol>
			{snapshots.length > 0 && (
				<p className="reveal text-[13px] text-muted-foreground">
					{shown.length < snapshots.length &&
						`The ${shown.length} newest of ${fmt.full(snapshots.length)} stored copies. `}
					A new copy is stored each day the CFPB publishes one: the first in full, later ones as only the
					complaints that changed. Any copy can be rebuilt from them and compared below.
				</p>
			)}
		</div>
	);
}

function PairPicker({
	pairs,
	selected,
	onSelect,
}: {
	pairs: History["changes"];
	selected: number;
	onSelect: (i: number) => void;
}) {
	if (pairs.length > PAIR_BUTTONS) {
		return (
			<label className="reveal flex flex-wrap items-center gap-3 text-sm">
				<span className="font-semibold">Compare copies</span>
				<select
					className="rounded-full border bg-card px-4 py-1.5 text-[13px] font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
					value={selected}
					onChange={(e) => onSelect(Number(e.target.value))}
				>
					{pairs.map((p, i) => (
						<option key={p.to_snapshot} value={i}>
							{fmt.date(p.from_snapshot)} → {fmt.date(p.to_snapshot)}
						</option>
					))}
				</select>
			</label>
		);
	}
	return (
		<fieldset className="reveal flex flex-wrap gap-2">
			<legend className="sr-only">Compare snapshots</legend>
			{pairs.map((p, i) => (
				<label key={p.to_snapshot} className="cursor-pointer">
					<input
						type="radio"
						name="snapshot-pair"
						className="peer sr-only"
						checked={i === selected}
						onChange={() => onSelect(i)}
					/>
					<span className="block rounded-full border px-4 py-1.5 text-[13px] font-semibold transition-colors hover:bg-muted peer-checked:border-foreground peer-checked:bg-foreground peer-checked:hover:bg-foreground peer-checked:text-background peer-focus-visible:ring-2 peer-focus-visible:ring-brand peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-background">
						{fmt.date(p.from_snapshot)} → {fmt.date(p.to_snapshot)}
					</span>
				</label>
			))}
		</fieldset>
	);
}

function PairDetail({
	pair,
	transitions,
}: {
	pair: History["changes"][number];
	transitions: History["transitions"];
}) {
	const kept = pair.complaints - pair.added;
	const tiles = [
		{ label: "New since the earlier file", value: pair.added, note: "published in between" },
		{
			label: "Changed",
			value: pair.changed,
			note: `${fmt.pct(pair.changed / Math.max(kept, 1))} of those in both files`,
		},
		{
			label: "Company response changed",
			value: pair.response_changed,
			note: "for example, closed after being in progress",
		},
		{ label: "Company name changed", value: pair.company_changed, note: "renamed, merged or re-spelled" },
		{ label: "Removed", value: pair.removed, note: "in the earlier file, gone from the later one" },
	];
	const top = Math.max(1, ...transitions.map((t) => t.complaints));
	return (
		<div className="space-y-5">
			<dl className="reveal grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
				{tiles.map((t) => (
					<div key={t.label} className="rounded-2xl border bg-card px-5 py-4 shadow-sm">
						<dt className="text-[13px] font-semibold text-muted-foreground">{t.label}</dt>
						<dd className="mt-1 font-semibold text-2xl tracking-tight tabular-nums">{fmt.full(t.value)}</dd>
						<dd className="text-[12px] text-muted-foreground">{t.note}</dd>
					</div>
				))}
			</dl>
			<div>
				<ChartCard
					title="How company responses moved"
					subtitle={`Complaints in both files whose response changed between ${fmt.date(pair.from_snapshot)} and ${fmt.date(pair.to_snapshot)}. Most common moves first.`}
					table={
						<NumbersTable
							head={["From", "To", "Complaints"]}
							rows={transitions.map((t) => [t.from_response, t.to_response, fmt.full(t.complaints)])}
						/>
					}
				>
					{transitions.length === 0 ? (
						<p className="text-sm text-muted-foreground">No response changed between these two files.</p>
					) : (
						<ul className="space-y-3">
							{transitions.map((t) => (
								<li key={`${t.from_response}>${t.to_response}`}>
									<div className="flex items-baseline justify-between gap-4 text-[13px]">
										<span>
											<span className="text-muted-foreground">{t.from_response}</span>
											<span aria-hidden="true"> → </span>
											<span className="sr-only"> to </span>
											<span className="font-semibold">{t.to_response}</span>
										</span>
										<span className="font-semibold tabular-nums">{fmt.full(t.complaints)}</span>
									</div>
									<div className="mt-1.5 h-2.5 rounded-full bg-muted" aria-hidden="true">
										<div
											className="h-full rounded-full bg-chart-5"
											style={{ width: `${Math.max(1, (t.complaints / top) * 100)}%` }}
										/>
									</div>
								</li>
							))}
						</ul>
					)}
				</ChartCard>
			</div>
		</div>
	);
}
