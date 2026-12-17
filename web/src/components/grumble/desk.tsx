import { ChevronLeft, ChevronRight } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "#/components/ui/button";
import { Input } from "#/components/ui/input";
import { Label } from "#/components/ui/label";
import {
	after,
	type Decision,
	type DeskSource,
	type Draft,
	type Guide,
	groups,
	KINDS,
	problem,
} from "#/lib/desk";
import { diff } from "#/lib/diff";
import { modelName } from "#/lib/model-name";
import { cn } from "#/lib/utils";

const STATES = {
	waiting: "Waiting",
	approved: "Approved",
	changed: "Fixed and approved",
	"sent back": "Sent back",
} as const;

const box =
	"w-full rounded-md border border-input bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 md:text-sm dark:bg-input/30";

/** What a person has begun on a draft but not decided. Kept while they look at another draft. */
type Work = {
	mode: "read" | "fix" | "send back";
	title: string;
	text: string;
	reason: string;
	wrong: boolean | null;
};
const untouched = (draft: Draft): Work => ({
	mode: "read",
	title: draft.title,
	text: draft.text,
	reason: "",
	wrong: null,
});
const workKey = (draft: Draft) => `${draft.id} ${draft.seen}`; // new wording starts afresh

/** The drafts and the decision on one of them. Drafts can quote text from outside, so everything
 * here is shown as plain text. The public page's examples come with `guides` for beginners. */
export function ApprovalDesk({ source, guides }: { source: DeskSource; guides?: Record<string, Guide> }) {
	const [drafts, setDrafts] = useState<Draft[] | null>(null);
	const [chosen, setChosen] = useState<string | null>(null);
	const [listOpen, setListOpen] = useState(false); // on a phone; a wide window always shows it
	const [work, setWork] = useState<Record<string, Work>>({});
	const [failed, setFailed] = useState("");
	const result = useRef<HTMLDivElement>(null);
	const choose = (id: string) => {
		setChosen(id);
		setListOpen(false);
		result.current?.focus({ preventScroll: true });
		// the top of the draft can be out of sight, above a long draft or list
		const top = result.current?.getBoundingClientRect().top ?? 0;
		if (top < 0 || top > window.innerHeight / 2) result.current?.scrollIntoView({ block: "start" });
	};

	const load = useCallback(async () => {
		try {
			const found = await source.load();
			const listed = groups(found).flatMap((g) => g.rows.map((r) => r.draft));
			setDrafts(found);
			setFailed("");
			setChosen((id) => id ?? (listed.find((d) => d.state === "waiting") ?? listed[0])?.id ?? null);
		} catch (error) {
			setFailed(error instanceof Error ? error.message : "The drafts couldn't be loaded.");
		}
	}, [source]);
	useEffect(() => void load(), [load]);

	if (failed)
		return (
			<div role="alert">
				<p className="text-destructive">{failed}</p>
				<Button variant="outline" className="mt-4" onClick={() => void load()}>
					Try again
				</Button>
			</div>
		);
	if (!drafts) return <p className="text-muted-foreground">Loading…</p>;
	const listed = groups(drafts);
	const inOrder = listed.flatMap((g) => g.rows.map((r) => r.draft));
	const position = inOrder.findIndex((d) => d.id === chosen);
	const draft = inOrder[position];
	if (!draft) return <p>No drafts need a decision.</p>;
	const guide = guides?.[draft.id];
	const waiting = drafts.filter((d) => d.state === "waiting").length;
	// the next one still waiting, starting again from the top after the last
	const next = [...inOrder.slice(position + 1), ...inOrder.slice(0, position)].find(
		(d) => d.state === "waiting",
	);
	const step = (by: 1 | -1) => {
		const to = inOrder[position + by];
		return (
			<Button
				type="button"
				variant="outline"
				size="icon"
				aria-label={by === 1 ? "Next draft" : "Previous draft"}
				disabled={!to}
				onClick={() => to && choose(to.id)}
			>
				{by === 1 ? <ChevronRight /> : <ChevronLeft />}
			</Button>
		);
	};

	return (
		<div className="grid items-start gap-6 lg:grid-cols-[17rem_minmax(0,1fr)] lg:gap-8">
			<nav aria-label="Drafts">
				<div className="flex items-center justify-between gap-3">
					<p className="font-medium text-sm">
						{waiting} of {drafts.length} waiting
					</p>
					<Button
						type="button"
						variant="outline"
						size="sm"
						className="lg:hidden"
						aria-expanded={listOpen}
						aria-controls="desk-list"
						onClick={() => setListOpen(!listOpen)}
					>
						{listOpen ? "Hide the list" : "Show the list"}
					</Button>
				</div>
				<div id="desk-list" className={cn("mt-3 gap-5 lg:grid", listOpen ? "grid" : "hidden")}>
					{listed.map((group) => (
						<section key={group.key} aria-label={group.heading || group.kind}>
							<p className="text-muted-foreground text-sm">{group.kind}</p>
							{group.heading && (
								<p className="mt-0.5 break-words font-medium text-sm leading-snug">{group.heading}</p>
							)}
							<ul className="mt-2 overflow-hidden rounded-2xl border bg-card">
								{group.rows.map(({ draft: d, label }) => (
									<li key={d.id} className="border-b last:border-b-0">
										<button
											type="button"
											aria-current={d.id === draft.id ? "true" : undefined}
											onClick={() => choose(d.id)}
											className={cn(
												"flex w-full items-baseline justify-between gap-3 border-l-2 border-l-transparent px-4 py-2.5 text-left text-sm outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
												d.id === draft.id && "border-l-brand bg-paper font-medium",
											)}
										>
											<span className="min-w-0 break-words">{label}</span>
											<span
												className={cn(
													"shrink-0 font-normal",
													d.state === "waiting" ? "text-brand" : "text-muted-foreground",
												)}
											>
												{d.state === "changed" ? "Fixed" : STATES[d.state]}
											</span>
										</button>
									</li>
								))}
							</ul>
						</section>
					))}
				</div>
			</nav>
			<div className="min-w-0">
				{/* always on the page, so a screen reader hears the result when it arrives */}
				<div ref={result} role="status" tabIndex={-1} className="scroll-mt-20 outline-none">
					{draft.state !== "waiting" && (
						<div className="mb-6 rounded-2xl border bg-paper p-5">
							<p className="font-medium">{STATES[draft.state]}</p>
							{guide && (
								<p className="mt-2">
									<span className="font-medium">
										{guide.fits.includes(draft.state)
											? "Your decision fits the evidence. "
											: "Look at the evidence again. "}
									</span>
									{guide.answer}
								</p>
							)}
							<p className="mt-2">
								{guide && <span className="font-medium">What this does on the real desk: </span>}
								{after(draft)}
							</p>
							{draft.reason && <p className="mt-1 text-muted-foreground">Reason: {draft.reason}</p>}
							{next && (
								<Button variant="outline" size="sm" className="mt-4" onClick={() => choose(next.id)}>
									Next waiting draft
								</Button>
							)}
						</div>
					)}
				</div>
				<div className="mb-3 flex items-center justify-between gap-3">
					<p className="text-muted-foreground text-sm">
						Draft {position + 1} of {inOrder.length}
					</p>
					<div className="flex gap-2">
						{step(-1)}
						{step(1)}
					</div>
				</div>
				{guide && (
					<dl className="mb-4 grid gap-3 rounded-2xl border border-brand/25 bg-brand/5 p-5 text-sm leading-relaxed sm:grid-cols-2">
						<div>
							<dt className="font-semibold">What this draft is</dt>
							<dd className="mt-1">{guide.about}</dd>
						</div>
						<div>
							<dt className="font-semibold">What to check</dt>
							<dd className="mt-1">{guide.check}</dd>
						</div>
					</dl>
				)}
				<DraftForm
					key={workKey(draft)}
					draft={draft}
					work={work[workKey(draft)] ?? untouched(draft)}
					setWork={(w) => setWork((all) => ({ ...all, [workKey(draft)]: w }))}
					decide={async (decision) => {
						await source.decide(decision);
						setWork(({ [workKey(draft)]: _, ...others }) => others);
						await load();
						result.current?.focus();
					}}
					reload={load}
				/>
			</div>
		</div>
	);
}

function DraftForm({
	draft,
	work,
	setWork,
	decide,
	reload,
}: {
	draft: Draft;
	work: Work;
	setWork: (w: Work) => void;
	decide: (d: Decision) => Promise<void>;
	reload: () => Promise<void>;
}) {
	const { mode, title, text, reason, wrong } = work;
	const [busy, setBusy] = useState(false);
	const [message, setMessage] = useState("");
	const form = useRef<HTMLFormElement>(null);
	const change = (part: Partial<Work>) => setWork({ ...work, ...part });
	function open(to: Work["mode"]) {
		setMessage("");
		setWork({ ...untouched(draft), mode: to });
		// the button that was pressed goes away, so move to what replaced it
		requestAnimationFrame(() =>
			form.current?.querySelector<HTMLElement>(to === "read" ? "h3" : "[data-first]")?.focus(),
		);
	}

	async function send(decision: Decision["decision"]) {
		const made = { id: draft.id, seen: draft.seen, decision, title, text, reason, wrong: wrong === true };
		const why =
			decision === "sent back" && wrong === null
				? "Say whether the draft is wrong or just not wanted."
				: problem(draft, made);
		if (why) return setMessage(why);
		setBusy(true);
		setMessage("");
		try {
			await decide(made);
		} catch (error) {
			setMessage(error instanceof Error ? error.message : "That couldn't be saved.");
		} finally {
			setBusy(false);
		}
	}

	return (
		<form
			ref={form}
			className="rounded-3xl border bg-card"
			onSubmit={(event: FormEvent) => {
				event.preventDefault();
				void send(mode === "fix" ? "changed" : mode === "send back" ? "sent back" : "approved");
			}}
		>
			<div className="grid gap-6 p-6 md:p-8">
				<div>
					<p className="text-muted-foreground text-sm">
						{KINDS[draft.kind]}
						{draft.drafted_at && `, written by ${modelName(draft.model)} on ${draft.drafted_at.slice(0, 10)}`}
					</p>
					<h3
						tabIndex={-1}
						className="mt-2 break-words font-semibold text-xl leading-snug tracking-tight outline-none"
					>
						{draft.title}
					</h3>
				</div>
				{mode === "fix" ? (
					<>
						<div className="grid gap-2">
							<Label htmlFor="desk-title">Title</Label>
							<Input
								id="desk-title"
								data-first
								value={title}
								onChange={(e) => change({ title: e.target.value })}
							/>
						</div>
						<div className="grid gap-2">
							<Label htmlFor="desk-text">Draft</Label>
							<textarea
								id="desk-text"
								value={text}
								onChange={(e) => change({ text: e.target.value })}
								wrap={draft.kind === "change" ? "off" : "soft"}
								spellCheck={draft.kind !== "change"}
								className={cn(
									box,
									"field-sizing-content max-h-[32rem] min-h-36",
									draft.kind === "change" && "font-mono",
								)}
							/>
						</div>
						<Changes draft={draft} title={title} text={text} />
					</>
				) : (
					<Wording draft={draft} />
				)}
				<section aria-label="Evidence" className="rounded-2xl bg-paper p-5">
					<h4 className="font-medium text-sm">Evidence the draft was written from</h4>
					{draft.evidence.length > 0 ? (
						<ul className="mt-3 grid gap-3 text-sm">
							{draft.evidence.map((e) =>
								typeof e === "string" ? (
									<li key={e} className="whitespace-pre-wrap break-words">
										{e}
									</li>
								) : (
									<li key={`${e.url} ${e.text}`} className="break-words">
										<a
											href={e.url}
											target="_blank"
											rel="noreferrer"
											className="text-brand underline underline-offset-2"
										>
											{e.source}
										</a>
										<p className="mt-0.5 whitespace-pre-wrap">{e.text}</p>
									</li>
								),
							)}
						</ul>
					) : (
						<p className="mt-3 text-sm">This draft came with no evidence.</p>
					)}
				</section>
				{mode === "send back" && (
					<fieldset className="grid gap-2">
						<legend className="mb-2 font-medium text-sm">Why are you sending it back?</legend>
						{(
							[
								[true, "It is wrong"],
								[false, "It isn't wrong, but I don't want it"],
							] as const
						).map(([value, label]) => (
							<label key={label} className="flex items-center gap-2 py-1 text-sm">
								<input
									type="radio"
									name="desk-wrong"
									data-first={value || undefined}
									checked={wrong === value}
									onChange={() => change({ wrong: value })}
									className="size-4 accent-brand"
								/>
								{label}
							</label>
						))}
					</fieldset>
				)}
				{mode !== "read" && (
					<div className="grid gap-2">
						<Label htmlFor="desk-reason">Reason</Label>
						<textarea
							id="desk-reason"
							value={reason}
							onChange={(e) => change({ reason: e.target.value })}
							rows={2}
							className={cn(box, "scroll-mb-32")}
						/>
					</div>
				)}
			</div>
			{/* stays in view while a long draft scrolls */}
			<div className="sticky bottom-0 rounded-b-3xl border-t bg-card px-6 py-4 md:px-8">
				{message && (
					<div role="alert" className="mb-3 text-destructive text-sm">
						<p>{message}</p>
						{message.includes("changed after you opened it") && (
							<Button
								type="button"
								variant="outline"
								size="sm"
								className="mt-2"
								onClick={() => void reload()}
							>
								Show the new text
							</Button>
						)}
					</div>
				)}
				<div className="flex flex-wrap gap-3">
					<Button type="submit" disabled={busy}>
						{mode === "fix" ? "Save my fix and approve" : mode === "send back" ? "Send back" : "Approve"}
					</Button>
					{mode === "read" ? (
						<>
							<Button type="button" variant="outline" disabled={busy} onClick={() => open("fix")}>
								Edit
							</Button>
							<Button type="button" variant="outline" disabled={busy} onClick={() => open("send back")}>
								Send back…
							</Button>
						</>
					) : (
						<Button type="button" variant="outline" disabled={busy} onClick={() => open("read")}>
							Cancel
						</Button>
					)}
				</div>
			</div>
		</form>
	);
}

/** The draft to read, exactly as it is written. */
function Wording({ draft }: { draft: Draft }) {
	if (draft.kind === "change")
		return (
			<section
				aria-label="Draft"
				// biome-ignore lint/a11y/noNoninteractiveTabindex: a long line scrolls sideways, also by keyboard
				tabIndex={0}
				className="max-h-[32rem] overflow-auto rounded-2xl border p-4"
			>
				<pre className="font-mono text-sm leading-relaxed">{draft.text}</pre>
			</section>
		);
	return (
		<section
			aria-label="Draft"
			className="max-w-[70ch] whitespace-pre-wrap break-words text-base leading-relaxed"
		>
			{draft.text}
		</section>
	);
}

/** The person's wording against the draft's. Marked by a line as well as a colour. */
function Changes({ draft, title, text }: { draft: Draft; title: string; text: string }) {
	const code = draft.kind === "change";
	const parts = useMemo(
		() => [
			{ name: "Title", pieces: diff(draft.title, title, "words") },
			{ name: "Draft", pieces: diff(draft.text, text, code ? "lines" : "words") },
		],
		[draft, title, text, code],
	);
	const changed = parts.filter((p) => p.pieces.some((piece) => piece.kind !== "same"));
	if (changed.length === 0) return null;
	return (
		<section aria-label="Your changes" className="rounded-2xl border p-5 text-sm leading-relaxed">
			<h4 className="font-medium">Your changes</h4>
			{changed.map((part) => (
				<p
					key={part.name}
					className={cn("mt-3 whitespace-pre-wrap break-words", code && part.name === "Draft" && "font-mono")}
				>
					{part.pieces.map((piece, n) => {
						const key = `${n} ${piece.kind}`;
						if (piece.kind === "same") return <span key={key}>{piece.text}</span>;
						return piece.kind === "removed" ? (
							<del key={key} className="bg-chart-4/15 decoration-chart-4">
								{piece.text}
							</del>
						) : (
							<ins key={key} className="bg-chart-1/15 decoration-chart-1 [del+&]:ml-1">
								{piece.text}
							</ins>
						);
					})}
				</p>
			))}
		</section>
	);
}
