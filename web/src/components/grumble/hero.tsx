import { ArrowDown } from "lucide-react";
import { Backdrop } from "#/components/site/backdrop";
import { Eyebrow } from "#/components/site/eyebrow";
import { GitHubIcon } from "#/components/site/github-icon";
import { fmt } from "#/lib/format";
import { stagger } from "#/lib/motion";
import { REPO } from "#/lib/repo";
import type { SiteData } from "#/lib/site-data";

/** The first screen: what Grumble is, the one hero number, and the mascot holding today's figures. */
export function Hero({ data }: { data: SiteData | null }) {
	const s = data?.summary;
	return (
		<section className="relative isolate overflow-hidden px-6 pt-16 pb-24 md:pt-24 md:pb-32">
			<Backdrop variant="postmark" />
			<div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-2">
				<div>
					<Eyebrow className="rise" style={stagger(0, 110, 160)}>
						Open data platform · CFPB consumer complaints
					</Eyebrow>
					<h1
						className="rise mt-4 text-balance font-medium text-4xl leading-[1.05] tracking-tight md:text-5xl lg:text-[3.5rem]"
						style={stagger(1, 110, 160)}
					>
						What consumers tell the CFPB about banks, lenders and credit bureaus
					</h1>
					<p
						className="rise mt-6 max-w-2xl text-lg text-muted-foreground leading-relaxed md:text-xl"
						style={stagger(2, 110, 160)}
					>
						The Consumer Financial Protection Bureau (CFPB) is the US agency that takes complaints about
						financial companies. Grumble collects those complaints every day, checks them, keeps track of how
						they change and turns them into the charts, reports and downloads on this site. Its AI runs on
						open models on the project's own machine.
					</p>
					<div className="rise mt-8 flex flex-wrap gap-3" style={stagger(3, 110, 160)}>
						<a
							href="#latest"
							className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 font-semibold text-[13px] text-primary-foreground transition hover:opacity-90 focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-background"
						>
							See the latest days <ArrowDown className="size-4" aria-hidden="true" />
						</a>
						<a
							href={REPO}
							className="inline-flex items-center gap-2 rounded-full border bg-background px-5 py-2.5 font-semibold text-[13px] transition hover:bg-muted focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-background"
						>
							<GitHubIcon className="size-4" /> See the code on GitHub
						</a>
					</div>
				</div>

				<div className="rise relative mx-auto w-full max-w-md" style={stagger(4, 110, 160)}>
					<div className="rounded-[2.5rem] border bg-card/80 p-8 shadow-brand/15 shadow-xl backdrop-blur-sm">
						<div className="flex items-center gap-4">
							<img src="/brand/grumble-192.png" alt="" width={72} height={72} className="size-18" />
							<div>
								<p className="font-semibold text-[13px] text-muted-foreground">Complaints on record</p>
								<p className="font-semibold text-5xl tracking-tight">
									{s ? fmt.full(s.complaints) : <span className="text-muted-foreground">…</span>}
								</p>
							</div>
						</div>
						<dl className="mt-8 grid grid-cols-2 gap-3">
							<Tile label="Companies" value={s ? fmt.full(s.companies) : null} />
							<Tile label="Last 30 days" value={s ? fmt.compact(s.last_30_days) : null} />
							<Tile label="Still in progress" value={s ? fmt.compact(s.in_progress) : null} />
							<Tile label="Answered on time" value={s ? fmt.pct(s.timely_share) : null} />
						</dl>
						<p className="mt-6 text-[13px] text-muted-foreground">
							{s ? (
								<>
									CFPB file of <time dateTime={s.snapshot_date}>{fmt.date(s.snapshot_date)}</time>, read
									daily; complaints since {fmt.year(s.first_complaint)}.
								</>
							) : (
								"Loading the latest snapshot…"
							)}
						</p>
					</div>
				</div>
			</div>
		</section>
	);
}

function Tile({ label, value }: { label: string; value: string | null }) {
	return (
		<div className="rounded-2xl border bg-paper/60 px-4 py-3">
			<dt className="font-semibold text-[13px] text-muted-foreground">{label}</dt>
			<dd className="mt-1 font-semibold text-2xl tracking-tight">{value ?? "…"}</dd>
		</div>
	);
}
