// The check on an AI reviewer's findings (scripts/ai-review.ts, #132).

export type Finding = { kind: "problem" | "suggestion"; page: string; saw: string; text: string };

// the snapshot marks roles and quotes names: - link "Data"; compare the words only
const words = (text: string) =>
	text
		.toLowerCase()
		.split(/[^\p{L}\p{N}.,%$]+/u)
		.filter(Boolean)
		.join(" ");

/** Whether the reviewer visited the page it names and the words it quotes were there. */
export function seenOn(finding: Finding, seen: Map<string, string>): boolean {
	const quoted = words(finding.saw);
	const shown = seen.get(finding.page);
	return shown !== undefined && quoted.split(" ").length >= 2 && words(shown).includes(quoted);
}
