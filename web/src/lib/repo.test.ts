import { expect, test } from "bun:test";
import { existsSync } from "node:fs";
import { CODE, onGitHub } from "./repo";

test("every file the site links to is in the repository", () => {
	const missing = Object.values(CODE).filter(
		(path) => !existsSync(new URL(`../../../${path}`, import.meta.url)),
	);
	expect(missing).toEqual([]);
});

test("a folder and a file get the right kind of GitHub link", () => {
	expect(onGitHub("tests")).toEndWith("/tree/main/tests");
	expect(onGitHub("forecast")).toEndWith("/blob/main/src/grumble/forecast.py");
});
