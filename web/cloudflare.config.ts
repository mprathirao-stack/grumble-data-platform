import { bindings, defineConfig } from "cf/config";

// The Cloudflare side of the app: its name, runtime settings, address and bindings. This file is
// the hosting's code: `cf deploy` creates or updates everything it declares, including the custom
// domain and its DNS record, so the hosting can be recreated from the repository (docs/operations.md,
// "Recreate the hosting"). `bun run cf-types` regenerates the TypeScript types after a change here.
//
// With GRUMBLE_DRILL=1 the config describes the same Worker under another name, on workers.dev only:
// `bun run recreate-drill` uses it to prove a rebuild works without touching the live site. (cf's
// --mode flag would be the usual way, but cf doesn't pass it to this project's Vite build.)
export const DRILL_NAME = "grumble-drill";

export default defineConfig(() => {
	const drill = process.env.GRUMBLE_DRILL === "1";
	return {
		worker: {
			name: drill ? DRILL_NAME : "grumble",
			compatibilityDate: "2025-09-02",
			compatibilityFlags: ["nodejs_compat"],
			entrypoint: "@tanstack/react-start/server-entry",
			observability: { enabled: true },
			// Readers' answers to "Was this page useful?" (migrations/). The drill copy has none: it
			// must leave nothing behind, and the form then says that answers can't be saved.
			env: (drill ? {} : { FEEDBACK: bindings.d1({ name: "grumble-feedback" }) }) as {
				FEEDBACK?: ReturnType<typeof bindings.d1>;
			},
			// The live site's address (a Custom Domain on the mprathi.com zone; Cloudflare adds the DNS
			// record). The drill copy has no domain and answers on its workers.dev address instead.
			...(drill ? { workersDev: true } : { domains: ["grumble.mprathi.com"] }),
		},
	};
});
