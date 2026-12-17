import { GitCommitVertical } from "lucide-react";
import { fmt } from "#/lib/format";
import type { SiteData } from "#/lib/site-data";

type Lake = NonNullable<SiteData["lake"]>;

/** Bytes as MB, to one decimal place. */
const megabytes = (bytes: number) =>
	`${(bytes / 1e6).toLocaleString("en-US", { maximumFractionDigits: 1 })} MB`;

/**
 * The bronze Iceberg table's commits, newest first. Each CFPB release is one commit, so the table
 * can be read, and the warehouse rebuilt, exactly as it was after any of them. After the first,
 * a copy is stored as its changes (#32): the rows that are new, changed or removed.
 */
export function LakeCommits({ lake }: { lake: Lake }) {
	const commits = [...lake.commits].reverse();
	return (
		<div className="reveal overflow-hidden rounded-3xl border bg-card shadow-sm">
			<div className="flex flex-wrap items-baseline justify-between gap-2 border-b px-6 py-4">
				<p className="font-semibold">Saved copies of the CFPB file</p>
				<p className="text-[13px] text-muted-foreground">
					<span className="font-mono">{lake.table}</span> · Apache Iceberg v{lake.format_version} ·{" "}
					{lake.columns} columns · {lake.schemas} schema version{lake.schemas === 1 ? "" : "s"} · partitioned
					by release
				</p>
			</div>
			<table className="w-full text-left text-[13px]">
				<thead className="bg-muted/60">
					<tr>
						<th className="px-6 py-2 font-semibold">CFPB file published</th>
						<th className="hidden px-6 py-2 font-semibold lg:table-cell">Committed</th>
						<th className="px-6 py-2 font-semibold">Stored as</th>
						<th className="hidden px-6 py-2 text-right font-semibold sm:table-cell">Complaints in copy</th>
						<th className="px-6 py-2 text-right font-semibold">Rows stored</th>
						<th className="px-6 py-2 text-right font-semibold">Size on disk</th>
						<th className="hidden px-6 py-2 font-semibold md:table-cell">Iceberg snapshot ID</th>
					</tr>
				</thead>
				<tbody>
					{commits.map((c) => (
						<tr key={c.snapshot_id} className="border-t">
							<td className="px-6 py-2">
								<span className="inline-flex items-center gap-1.5 font-semibold">
									<GitCommitVertical className="size-4 text-brand" aria-hidden="true" />
									{c.release ? fmt.date(c.release) : "—"}
									{c.snapshot_id === lake.current_snapshot_id && (
										<span className="rounded-full bg-brand/10 px-2 py-0.5 font-semibold text-[11px] text-brand">
											current
										</span>
									)}
								</span>
							</td>
							<td className="hidden px-6 py-2 text-muted-foreground lg:table-cell">
								<time dateTime={c.committed_at}>{fmt.date(c.committed_at)}</time>
							</td>
							<td className="px-6 py-2">
								{c.stored_as === "changes" ? "Changes" : c.stored_as === "full" ? "Full copy" : "—"}
							</td>
							<td className="hidden px-6 py-2 text-right tabular-nums sm:table-cell">
								{c.copy_rows === null ? "—" : fmt.full(c.copy_rows)}
							</td>
							<td className="px-6 py-2 text-right tabular-nums">{fmt.full(c.added_rows)}</td>
							<td className="px-6 py-2 text-right tabular-nums">
								{c.bytes === null ? "—" : megabytes(c.bytes)}
							</td>
							<td className="hidden px-6 py-2 font-mono text-muted-foreground md:table-cell">
								{c.snapshot_id}
							</td>
						</tr>
					))}
				</tbody>
			</table>
			<p className="border-t px-6 py-3 text-[12px] text-muted-foreground">
				Each row is one saved copy. Apache Iceberg, the storage format, logs every addition as a commit, so an
				older state of the data can always be found again. The first copy is stored in full; later ones as
				their changes: the complaints that are new or changed, and one row for each removed. Any copy can be
				rebuilt exactly from them, and each change file was checked that way before it was kept. Copies stored
				before changes were kept this way stay full.
			</p>
		</div>
	);
}
