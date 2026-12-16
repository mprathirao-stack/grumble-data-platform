// What a person changed in a draft, for the approval desk: the words (or the lines, for code) that
// were kept, removed and added.

export type Piece = { kind: "same" | "removed" | "added"; text: string };

const LARGEST = 1_000_000; // table cells: past this, show the old and the new text whole

export function diff(before: string, after: string, by: "words" | "lines"): Piece[] {
	const split = (text: string) => text.match(by === "lines" ? /[^\n]*\n|[^\n]+/g : /\s+|\S+/g) ?? [];
	const a = split(before);
	const b = split(after);
	const pieces: Piece[] = [];
	const add = (kind: Piece["kind"], text: string) => {
		const last = pieces.at(-1);
		if (last?.kind === kind) last.text += text;
		else if (text) pieces.push({ kind, text });
	};

	// most edits are small, so only compare what lies between the first and the last change
	let start = 0;
	while (start < a.length && start < b.length && a[start] === b[start]) start++;
	let end = 0;
	while (end < a.length - start && end < b.length - start && a[a.length - 1 - end] === b[b.length - 1 - end])
		end++;
	const old = a.slice(start, a.length - end);
	const now = b.slice(start, b.length - end);

	add("same", a.slice(0, start).join(""));
	if (old.length * now.length > LARGEST) {
		add("removed", old.join(""));
		add("added", now.join(""));
	} else {
		// shared[i][j]: how many pieces old[i..] and now[j..] have in common, in order
		const shared = Array.from({ length: old.length + 1 }, () => new Array<number>(now.length + 1).fill(0));
		const at = (i: number, j: number) => shared[i]?.[j] ?? 0;
		for (let i = old.length - 1; i >= 0; i--)
			for (let j = now.length - 1; j >= 0; j--)
				(shared[i] as number[])[j] =
					old[i] === now[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
		let i = 0;
		let j = 0;
		while (i < old.length || j < now.length) {
			if (i < old.length && j < now.length && old[i] === now[j]) {
				add("same", old[i++] as string);
				j++;
			} else if (i < old.length && (j === now.length || at(i + 1, j) >= at(i, j + 1)))
				add("removed", old[i++] as string);
			else add("added", now[j++] as string);
		}
	}
	add("same", a.slice(a.length - end).join(""));
	return phrases(pieces);
}

/** Changed words with only a space between them become one change, so a reworded phrase reads as the
 * old phrase and then the new one. */
function phrases(pieces: Piece[]): Piece[] {
	const joined: Piece[] = [];
	let removed = "";
	let added = "";
	const flush = () => {
		if (removed) joined.push({ kind: "removed", text: removed });
		if (added) joined.push({ kind: "added", text: added });
		removed = added = "";
	};
	pieces.forEach((piece, n) => {
		const between = (removed || added) && n < pieces.length - 1 && /^[^\S\n]+$/.test(piece.text);
		if (piece.kind === "removed") removed += piece.text;
		else if (piece.kind === "added") added += piece.text;
		else if (between) {
			removed += piece.text;
			added += piece.text;
		} else {
			flush();
			joined.push(piece);
		}
	});
	flush();
	return joined;
}
