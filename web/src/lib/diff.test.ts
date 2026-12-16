import { expect, test } from "bun:test";
import { diff, type Piece } from "./diff";

const side = (pieces: Piece[], without: Piece["kind"]) =>
	pieces
		.filter((p) => p.kind !== without)
		.map((p) => p.text)
		.join("");

test("only the changed words are marked", () => {
	expect(diff("the disk was full", "the file was full", "words")).toEqual([
		{ kind: "same", text: "the " },
		{ kind: "removed", text: "disk" },
		{ kind: "added", text: "file" },
		{ kind: "same", text: " was full" },
	]);
});

test("code is compared line by line", () => {
	expect(diff("a\nb\nc\n", "a\nc\nd\n", "lines")).toEqual([
		{ kind: "same", text: "a\n" },
		{ kind: "removed", text: "b\n" },
		{ kind: "same", text: "c\n" },
		{ kind: "added", text: "d\n" },
	]);
});

test("both texts can be read back from the pieces, however large the change", () => {
	const long = (word: string) => Array.from({ length: 2000 }, (_, n) => `${word}${n}`).join(" ");
	for (const [before, after] of [
		["", "new"],
		["old", ""],
		["same", "same"],
		["a b a b", "b a b a c"],
		[long("x"), long("y")],
	] as const) {
		const pieces = diff(before, after, "words");
		expect(side(pieces, "added")).toBe(before);
		expect(side(pieces, "removed")).toBe(after);
	}
});
