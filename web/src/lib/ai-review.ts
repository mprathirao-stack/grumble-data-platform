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

/** Whether a finding is about a control that only this tool failed to use. The report's instructions say
 * not to report those, and the model does it anyway. `failed` holds the names as the model wrote them. */
export function blamesTool(finding: Finding, failed: Iterable<string>): boolean {
	const saw = ` ${words(finding.saw)} `;
	const text = finding.text.toLowerCase();
	for (const control of failed) {
		const name = words(control);
		if (!name) continue;
		if (saw.includes(` ${name} `)) return true;
		const bare = control.toLowerCase().replace(/[\s:]+$/, "");
		if ([`'${bare}'`, `"${bare}"`, `“${bare}”`, `‘${bare}’`].some((quoted) => text.includes(quoted)))
			return true;
	}
	return false;
}

// where the site's own pages get the query engine and the notebook's files
const LIBRARIES = ["https://cdn.jsdelivr.net", "https://extensions.duckdb.org"];

/** What a reviewer's browser may load: reads of the site, and the libraries its pages need. It can't
 * open a page of another site, and it can't send anything. */
export function mayLoad(request: { url: string; method: string; isPage: boolean }, site: string): boolean {
	if (!["GET", "HEAD"].includes(request.method)) return false;
	const { origin } = new URL(request.url);
	return origin === new URL(site).origin || (!request.isPage && LIBRARIES.includes(origin));
}
