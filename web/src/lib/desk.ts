import { z } from "zod";

// The approval desk (#129). One page, two desks behind it: the maintainer's (src/grumble/desk_server.py,
// on their machine and behind a password) and the public one, which keeps example drafts in the
// visitor's browser.

export const KINDS = {
	incident: "Incident draft",
	prd: "Product requirement",
	issue: "Draft issue",
	change: "Code change",
	example: "Made-up example",
} as const;

/** What a draft was written from: a line of text, or words from a page of this project on GitHub.
 * Drafts can quote text from outside, so no other address becomes a link. */
export const Evidence = z.union([
	z.string(),
	z.object({
		source: z.string(),
		url: z.string().startsWith("https://github.com/mprathirao-stack/grumble-data-platform/"),
		text: z.string(),
	}),
]);

export const Draft = z.object({
	id: z.string(),
	kind: z.enum(["incident", "prd", "issue", "change", "example"]),
	title: z.string(),
	text: z.string(),
	evidence: z.array(Evidence),
	model: z.string(),
	drafted_at: z.string(),
	state: z.enum(["waiting", "approved", "changed", "sent back"]),
	reason: z.string(),
	/** Names the exact wording the person read; a decision on any other wording is refused. */
	seen: z.string(),
});
export type Draft = z.infer<typeof Draft>;
export const Drafts = z.object({ brief: z.string(), drafts: z.array(Draft) });

export type Decision = {
	id: string;
	seen: string;
	decision: "approved" | "changed" | "sent back";
	title: string;
	text: string;
	reason: string;
	wrong: boolean;
};

/** Where drafts come from and decisions go. `decide` throws an error with a message to show. */
export type DeskSource = {
	load(): Promise<Draft[]>;
	decide(decision: Decision): Promise<void>;
};

// the order a requirements document is read in, the same as SECTIONS in src/grumble/prd.py
const PRD_SECTIONS = ["problem", "users", "scope", "not-in-scope", "targets", "risks", "questions"];

export type Group = { key: string; kind: string; heading: string; rows: { draft: Draft; label: string }[] };

/** The list as it is shown: the sections of one requirements document together and in reading order,
 * and every other draft under its kind. Groups keep the order their first draft came in. */
export function groups(drafts: Draft[]): Group[] {
	const found = new Map<string, Group>();
	const place = (draft: Draft) => PRD_SECTIONS.indexOf(draft.id.replace(/^prd-\d+-/, ""));
	for (const draft of drafts) {
		const document = draft.kind === "prd" && place(draft) >= 0 ? /^prd-\d+/.exec(draft.id)?.[0] : undefined;
		const key = document ?? draft.kind;
		// a section's title is "Problem: the document's title"
		const [, section, title] = (document && /^([^:]+): (.+)$/s.exec(draft.title)) || [];
		const group = found.get(key) ?? { key, kind: KINDS[draft.kind], heading: title ?? "", rows: [] };
		group.heading ||= title ?? "";
		group.rows.push({ draft, label: section ?? draft.title });
		found.set(key, group);
	}
	for (const group of found.values())
		if (group.key !== "prd" && group.key.startsWith("prd"))
			group.rows.sort((a, b) => place(a.draft) - place(b.draft));
	return [...found.values()];
}

/** Why a decision can't be made yet, or null. The maintainer's server checks all of it again. */
export function problem(draft: Draft, d: Decision): string | null {
	const edited = d.title !== draft.title || d.text !== draft.text;
	if (d.decision === "approved" && edited) return "You edited the draft. Save your fix instead.";
	if (d.decision === "changed" && !edited) return "Nothing was changed. Approve the draft instead.";
	if (d.decision === "changed" && !(d.title.trim() && d.text.trim()))
		return "A fixed draft needs a title and a text.";
	if (d.decision !== "approved" && !d.reason.trim()) return "Give a reason, so the next draft can be better.";
	return null;
}

const AFTER: Record<Draft["kind"], { yes: string; no: string }> = {
	incident: {
		yes: "The public status page now shows this wording and says a person checked it.",
		no: "The public status page drops the draft.",
	},
	prd: {
		yes: "The section goes into the requirements document, marked as accepted or as a person's words.",
		no: "The section stays out of the document, and the reason is kept.",
	},
	issue: {
		yes: "A separate command opens this wording as an issue on GitHub.",
		no: "No issue is opened, and the same feedback isn't drafted again.",
	},
	change: {
		yes: "A separate command opens a draft pull request, where the project's tests run on it.",
		no: "The code stays as it is.",
	},
	example: {
		yes: "The complaints page shows this wording, marked as made up, after the next daily run.",
		no: "The complaints page shows no example for this kind of complaint.",
	},
};

/** What follows from the decision on a draft. */
export const after = (draft: Draft) => AFTER[draft.kind][draft.state === "sent back" ? "no" : "yes"];

const EXAMPLES = [
	{
		id: "incident-example",
		kind: "incident",
		title: "Likely cause: the disk was full",
		text: "The run stopped because there was no space left to save the download.\n\nTo check next:\n- Free some space and run it again.",
		evidence: [
			"[log] check failed: the download address answered 404 Not Found",
			"[disk] 412 GB free when the run started",
			"[previous run] succeeded the day before with the same code",
		],
	},
	{
		id: "prd-example",
		kind: "prd",
		title: "Targets for the reader form",
		text: "- 90% of visitors answer the form in the first month.\n- The form asks for 0 personal details.",
		evidence: [
			"[issue] Readers can say whether a page was useful and what was confusing.",
			"[issue] The form must not ask for names or contact details.",
			"[check] 90% doesn't appear in any source.",
		],
	},
	{
		id: "issue-example",
		kind: "issue",
		title: "Link the findings report back to the site",
		text: "The findings report opens without the site's menu, so the only way back is the browser's button.\n\nSource: 2 AI reviewers.",
		evidence: [
			"[AI reviewer, first visit] I opened Findings and could not see how to return.",
			"[AI reviewer, keyboard only] No link on this page leads to the other pages.",
		],
	},
	{
		id: "change-example",
		kind: "change",
		title: "Add a link back to the site",
		text: '--- a/notebooks/findings.py\n+++ b/notebooks/findings.py\n@@ -12,3 +12,4 @@\n def title(mo):\n+    mo.md("[Back to Grumble](/)")\n     mo.md("# Findings")\n     return\n',
		evidence: [
			"[issue] Link the findings report back to the site",
			"[files] 1 file and 1 line changed. The agent may edit this folder.",
			"[tests] Not run yet. They run on the pull request.",
		],
	},
] as const;

/** What a beginner needs to judge an example draft, and what its evidence says once they have. */
export type Guide = {
	about: string;
	check: string;
	answer: string;
	/** The decisions that fit the evidence. */
	fits: Draft["state"][];
};

export const EXAMPLE_GUIDES: Record<(typeof EXAMPLES)[number]["id"], Guide> = {
	"incident-example": {
		about: "The daily update failed, and the AI was asked why. Its draft goes on the public status page.",
		check: "Does the evidence support the cause the AI gives?",
		answer:
			"The draft is wrong. The disk had 412 GB free, and the log says the file's address wasn't found (error 404). Fixing it or sending it back both fit.",
		fits: ["changed", "sent back"],
	},
	"prd-example": {
		about:
			"The plan is a small form that asks readers whether a page was useful. Targets say how to tell if it worked, and the AI drafted two.",
		check: "Where does each number come from?",
		answer:
			"The 90% is invented: no source mentions it. The second target is supported. Removing the first one or sending the draft back both fit.",
		fits: ["changed", "sent back"],
	},
	"issue-example": {
		about:
			"Two AI reviewers had the same trouble on the site. The AI wrote it up as an issue, which is a task logged on GitHub.",
		check: "Did the reviewers report what the draft says?",
		answer:
			"The draft matches its evidence, so approving it fits. Sending it back as not wanted can be right too: a true problem isn't always worth the work.",
		fits: ["approved", "changed", "sent back"],
	},
	"change-example": {
		about:
			"The AI wrote code for the task in the draft before this one. A line that starts with + is added, and the others stay as they are.",
		check: "Does it do what the task asks, and nothing else?",
		answer:
			"It does: one added line puts in the link, so approving it fits. This isn't the last check. The project's tests run next, and a person reviews the change before it goes live.",
		fits: ["approved", "changed"],
	},
};

const KEY = "desk-examples";
const Saved = z.record(z.string(), Draft.pick({ title: true, text: true, state: true, reason: true }));
type Saved = z.infer<typeof Saved>;
type Store = Pick<Storage, "getItem" | "setItem">;

function saved(store: Store): Saved {
	try {
		return Saved.parse(JSON.parse(store.getItem(KEY) ?? "{}"));
	} catch {
		return {}; // blocked or unreadable storage: start from the examples
	}
}

/** The public desk: made-up drafts, with decisions kept in this browser only. */
export function exampleDesk(store: Store): DeskSource & { reset(): void } {
	let decided = saved(store);
	const keep = (next: Saved) => {
		decided = next;
		try {
			store.setItem(KEY, JSON.stringify(next));
		} catch {
			// without storage the decisions last until the page is closed
		}
	};
	const drafts = (): Draft[] =>
		EXAMPLES.map((e) => {
			const draft = {
				...e,
				evidence: [...e.evidence],
				model: "an example",
				drafted_at: "",
				state: "waiting" as const,
				reason: "",
				...decided[e.id],
			};
			return { ...draft, seen: JSON.stringify([draft.title, draft.text]) };
		});
	return {
		load: async () => drafts(),
		decide: async (d) => {
			const draft = drafts().find((x) => x.id === d.id);
			if (!draft) throw new Error("That draft isn't here any more.");
			const why = problem(draft, d);
			if (why) throw new Error(why);
			const { title, text } = d.decision === "changed" ? d : draft;
			keep({ ...decided, [d.id]: { title, text, state: d.decision, reason: d.reason.trim() } });
		},
		reset: () => keep({}),
	};
}
