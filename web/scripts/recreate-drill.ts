// Recreate drill (#39): proves the hosting can be rebuilt from this repository alone.
// Deploys the same Worker from cloudflare.config.ts under the drill name (workers.dev only, no
// custom domain), checks that its pages and data answer, then deletes it. Prints the times for
// docs/operations.md. The live site is never touched: production stays on its own name and domain.
import { spawnSync } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import { DRILL_NAME } from "../cloudflare.config";

const PAGES = ["/", "/status", "/data/site.json", "/data/status.json"];

function run(cmd: string[], env: Record<string, string> = {}): string {
	const [bin = "", ...args] = cmd;
	const res = spawnSync(bin, args, { encoding: "utf8", env: { ...process.env, ...env } });
	const out = `${res.stdout}\n${res.stderr}`;
	if (res.status !== 0) throw new Error(`${cmd.join(" ")} exited with ${res.status}\n${out}`);
	return out;
}

async function answers(url: string, tries = 30): Promise<number> {
	for (let i = 0; i < tries; i++) {
		const res = await fetch(url).catch(() => null);
		if (res?.ok) return res.status;
		await sleep(2000); // a new workers.dev address can take a few seconds to resolve
	}
	throw new Error(`${url} did not answer`);
}

const seconds = (t0: number) => ((performance.now() - t0) / 1000).toFixed(0);
const t0 = performance.now();
let deployed = false;
try {
	const output = run(["bunx", "cf", "deploy"], { GRUMBLE_DRILL: "1" });
	deployed = true;
	const url = output.match(new RegExp(`https://${DRILL_NAME}\\.[a-z0-9-]+\\.workers\\.dev`))?.[0];
	if (!url) throw new Error(`no workers.dev address in the deploy output:\n${output}`);
	console.log(`deployed ${DRILL_NAME} in ${seconds(t0)} s`);
	const t1 = performance.now();
	for (const page of PAGES) {
		const status = await answers(url + page);
		console.log(`  ${page} → ${status}`);
	}
	const site = (await (await fetch(`${url}/data/site.json`)).json()) as { summary: { complaints: number } };
	console.log(`  site data: ${site.summary.complaints.toLocaleString("en-US")} complaints`);
	console.log(`every page answered ${seconds(t1)} s after the deploy; ${seconds(t0)} s in all`);
} finally {
	if (deployed) {
		run(["bunx", "cf", "workers", "delete", DRILL_NAME, "--force"]);
		console.log(`deleted ${DRILL_NAME}`);
	}
}
