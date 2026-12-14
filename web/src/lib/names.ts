// Company names in the complaint data are often all capitals ("BANK OF AMERICA, NATIONAL ASSOCIATION").
// tidyName shows them in title case for reading; names already in mixed case are left as they are.

/** Words that stay lower case inside a name. */
const SMALL = new Set(["of", "and", "the", "for", "de", "in"]);
/** Abbreviations and brand spellings that title case would get wrong. */
const KEEP: Record<string, string> = {
	JPMORGAN: "JPMorgan",
	TD: "TD",
	US: "US",
	USA: "USA",
	PNC: "PNC",
	BMO: "BMO",
	HSBC: "HSBC",
	BNY: "BNY",
	UMB: "UMB",
	USAA: "USAA",
	LLC: "LLC",
};

function titleWord(word: string, first: boolean): string {
	if (KEEP[word]) return KEEP[word];
	// initials (N.A., U.S.) and names joined by & (M&T) stay in capitals
	if (/^([A-Z]\.)+$/.test(word) || word.includes("&")) return word;
	const lower = word.toLowerCase();
	if (!first && SMALL.has(lower)) return lower;
	return lower.replace(/^[a-z]/, (c) => c.toUpperCase());
}

export function tidyName(name: string): string {
	let out = name.trim();
	const the = /,\s*the$/i;
	if (the.test(out)) out = `The ${out.replace(the, "")}`;
	if (out !== out.toUpperCase() && !/^The [A-Z ,.&]+$/.test(out)) return out;
	return out
		.split(" ")
		.map((w, i) => {
			// keep punctuation around a word ("(GEORGIA)," ) and title-case what is inside
			const m = w.match(/^([^A-Za-z0-9&.]*)(.*?)([,;:)]*)$/);
			const [lead, core, trail] = [m?.[1] ?? "", m?.[2] ?? w, m?.[3] ?? ""];
			return `${lead}${titleWord(core.toUpperCase(), i === 0)}${trail}`;
		})
		.join(" ");
}

/** Legal endings dropped from a short name: "Bank of America, National Association" -> "Bank of America". */
const ENDINGS =
	/(,?\s+(Inc\.?|Corporation|Corp\.?|Company|Co\.|LLC|L\.P\.|N\.A\.|National Association|Financial Corporation))+$/i;

/** A tidied name without its legal ending, for tight spaces such as chart labels. */
export function shortName(name: string): string {
	const tidy = tidyName(name);
	const short = tidy.replace(ENDINGS, "").replace(/[,&\s]+$/, "");
	return short.length >= 3 ? short : tidy;
}
