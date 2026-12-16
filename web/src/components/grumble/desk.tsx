import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Button } from "#/components/ui/button";
import { Input } from "#/components/ui/input";
import { Label } from "#/components/ui/label";
import { after, type Decision, type DeskSource, type Draft, KINDS, problem } from "#/lib/desk";
import { cn } from "#/lib/utils";

const STATES = {
	waiting: "Waiting",
	approved: "Approved",
	changed: "Fixed and approved",
	"sent back": "Sent back",
} as const;

const box =
	"w-full rounded-md border border-input bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 md:text-sm dark:bg-input/30";

/** The drafts and the decision on one of them. Drafts can quote text from outside, so everything
 * here is shown as plain text. */
export function ApprovalDesk({ source }: { source: DeskSource }) {
	const [drafts, setDrafts] = useState<Draft[] | null>(null);
	const [chosen, setChosen] = useState<string | null>(null);
	const [failed, setFailed] = useState("");
	const result = useRef<HTMLDivElement>(null);
	const choose = (id: string) => {
		setChosen(id);
		// the draft can be out of sight: below the list on a phone, or above a long list
		const top = result.current?.getBoundingClientRect().top ?? 0;
		if (top < 0 || top > window.innerHeight / 2) result.current?.scrollIntoView({ block: "start" });
	};

	const load = useCallback(async () => {
		try {
			const found = await source.load();
			setDrafts(found);
			setFailed("");
			setChosen((id) => id ?? (found.find((d) => d.state === "waiting") ?? found[0])?.id ?? null);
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
	const draft = drafts.find((d) => d.id === chosen);
	if (!draft) return <p>No drafts need a decision.</p>;
	const waiting = drafts.filter((d) => d.state === "waiting");
	const next = waiting.find((d) => d.id !== draft.id);

	return (
		<div className="grid items-start gap-8 lg:grid-cols-[17rem_minmax(0,1fr)]">
			<nav aria-label="Drafts">
				<p className="font-medium text-sm">
					{waiting.length} of {drafts.length} waiting
				</p>
				<ul className="mt-3 grid gap-2">
					{drafts.map((d) => (
						<li key={d.id}>
							<button
								type="button"
								aria-current={d.id === draft.id ? "true" : undefined}
								onClick={() => choose(d.id)}
								className={cn(
									"w-full rounded-2xl border bg-card p-4 text-left hover:border-foreground/40",
									d.id === draft.id && "border-foreground",
								)}
							>
								<span className="block text-muted-foreground text-sm">{KINDS[d.kind]}</span>
								<span className="mt-1 block break-words font-medium leading-snug">{d.title}</span>
								<span
									className={cn(
										"mt-2 block text-sm",
										d.state === "waiting" ? "text-brand" : "text-muted-foreground",
									)}
								>
									{STATES[d.state]}
								</span>
							</button>
						</li>
					))}
				</ul>
			</nav>
			<div className="min-w-0">
				{/* always on the page, so a screen reader hears the result when it arrives */}
				<div ref={result} role="status" tabIndex={-1} className="scroll-mt-20 outline-none">
					{draft.state !== "waiting" && (
						<div className="mb-6 rounded-2xl border bg-paper p-5">
							<p className="font-medium">{STATES[draft.state]}</p>
							<p className="mt-1">{after(draft)}</p>
							{draft.reason && <p className="mt-1 text-muted-foreground">Reason: {draft.reason}</p>}
							{next && (
								<Button variant="outline" size="sm" className="mt-4" onClick={() => choose(next.id)}>
									Next draft
								</Button>
							)}
						</div>
					)}
				</div>
				<DraftForm
					key={`${draft.id} ${draft.seen}`}
					draft={draft}
					decide={async (decision) => {
						await source.decide(decision);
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
	decide,
	reload,
}: {
	draft: Draft;
	decide: (d: Decision) => Promise<void>;
	reload: () => Promise<void>;
}) {
	const [title, setTitle] = useState(draft.title);
	const [text, setText] = useState(draft.text);
	const [reason, setReason] = useState("");
	const [wrong, setWrong] = useState(false);
	const [busy, setBusy] = useState(false);
	const [message, setMessage] = useState("");
	const edited = title !== draft.title || text !== draft.text;

	async function send(decision: Decision["decision"]) {
		const made = { id: draft.id, seen: draft.seen, decision, title, text, reason, wrong };
		const why = problem(draft, made);
		if (why) return setMessage(why);
		setBusy(true);
		setMessage("");
		try {
			await decide(made);
			setReason("");
			setWrong(false);
		} catch (error) {
			setMessage(error instanceof Error ? error.message : "That couldn't be saved.");
		} finally {
			setBusy(false);
		}
	}

	return (
		<form
			className="grid gap-6 rounded-3xl border bg-card p-6 md:p-8"
			onSubmit={(event: FormEvent) => {
				event.preventDefault();
				void send(edited ? "changed" : "approved");
			}}
		>
			<p className="text-muted-foreground text-sm">
				{KINDS[draft.kind]}
				{draft.drafted_at && `, written by ${draft.model} on ${draft.drafted_at.slice(0, 10)}`}
			</p>
			<div className="grid gap-2">
				<Label htmlFor="desk-title">Title</Label>
				<Input id="desk-title" value={title} onChange={(e) => setTitle(e.target.value)} />
			</div>
			<div className="grid gap-2">
				<Label htmlFor="desk-text">Draft</Label>
				<textarea
					id="desk-text"
					value={text}
					onChange={(e) => setText(e.target.value)}
					wrap={draft.kind === "change" ? "off" : "soft"}
					spellCheck={draft.kind !== "change"}
					className={cn(
						box,
						"field-sizing-content max-h-[32rem] min-h-36",
						draft.kind === "change" && "font-mono",
					)}
				/>
			</div>
			<section aria-label="Evidence" className="rounded-2xl bg-paper p-5">
				<h3 className="font-medium text-sm">Evidence the draft was written from</h3>
				{draft.evidence.length > 0 ? (
					<ul className="mt-3 grid gap-2 text-sm">
						{draft.evidence.map((line) => (
							<li key={line} className="whitespace-pre-wrap break-words">
								{line}
							</li>
						))}
					</ul>
				) : (
					<p className="mt-3 text-sm">This draft came with no evidence.</p>
				)}
			</section>
			<div className="grid gap-2">
				<Label htmlFor="desk-reason">Reason (needed to fix or send back)</Label>
				<textarea
					id="desk-reason"
					value={reason}
					onChange={(e) => setReason(e.target.value)}
					rows={2}
					className={box}
				/>
				<label className="mt-1 flex items-center gap-2 text-sm">
					<input type="checkbox" checked={wrong} onChange={(e) => setWrong(e.target.checked)} />
					If I send it back: it is wrong, not just unwanted
				</label>
			</div>
			{message && (
				<div role="alert" className="text-destructive">
					<p>{message}</p>
					{message.includes("changed after you opened it") && (
						<Button type="button" variant="outline" size="sm" className="mt-2" onClick={() => void reload()}>
							Show the new text
						</Button>
					)}
				</div>
			)}
			<div className="flex flex-wrap gap-3">
				<Button type="submit" disabled={busy}>
					{edited ? "Save my fix and approve" : "Approve"}
				</Button>
				<Button type="button" variant="outline" disabled={busy} onClick={() => void send("sent back")}>
					Send back
				</Button>
			</div>
		</form>
	);
}
