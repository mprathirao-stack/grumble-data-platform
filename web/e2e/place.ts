import { copyFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";

// Run by playwright.config.ts just before the dev server starts. Files added while it runs are only
// served once it has noticed them, which on a busy machine can be after a test has asked for them.
// Real published data (local runs after `grumble publish`) is left as it is.

const data = new URL("../public/data/", import.meta.url);
const fixtures = new URL("./fixtures/", import.meta.url);

mkdirSync(data, { recursive: true });
for (const name of ["site.json", "status.json", "journey.json"]) {
	if (!existsSync(new URL(name, data))) copyFileSync(new URL(name, fixtures), new URL(name, data));
}
for (const name of ["companies/", "tables/"]) {
	const from = new URL(name, fixtures);
	const to = new URL(name, data);
	if (existsSync(new URL("index.json", to))) continue;
	mkdirSync(to, { recursive: true });
	for (const file of readdirSync(from)) copyFileSync(new URL(file, from), new URL(file, to));
}
