import { copyFileSync, existsSync, mkdirSync, readdirSync, renameSync } from "node:fs";

// Test workers run in parallel and set up the same fixtures in public/data. Each file is written under a
// temporary name and renamed into place, so no worker ever serves a half-written file.

/** Put one fixture file in place, unless a file (perhaps real published data) is already there. */
export function place(from: URL, to: URL) {
	if (existsSync(to)) return;
	const part = new URL(`${to.href}.${process.pid}.part`);
	copyFileSync(from, part);
	renameSync(part, to);
}

/** Put a folder of fixtures in place, index.json last: once it exists, the rest are there too. */
export function placeFolder(fixtures: URL, folder: URL, names: string[] = readdirSync(fixtures)) {
	if (existsSync(new URL("index.json", folder))) return;
	mkdirSync(folder, { recursive: true });
	const ordered = [...names.filter((n) => n !== "index.json"), ...names.filter((n) => n === "index.json")];
	for (const name of ordered) place(new URL(name, fixtures), new URL(name, folder));
}
