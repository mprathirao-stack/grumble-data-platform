import { defineConfig } from "cf/config";

// The Cloudflare side of the app: its name, runtime settings, address and bindings. This file is
// the hosting's code: `cf deploy` creates or updates everything it declares, including the custom
// domain and its DNS record, so the hosting can be recreated from the repository (docs/operations.md,
// "Recreate the hosting"). `bun run cf-types` regenerates the TypeScript types after a change here.
//
// Modes: production (the default for builds) is the live site. The "drill" mode is the same Worker
// under another name, on workers.dev only, used by `bun run recreate-drill` to prove a rebuild works
// without touching the live site.
export const DRILL_NAME = "grumble-drill";

export default defineConfig(({ mode }) => {
	const drill = mode === "drill";
	return {
		worker: {
			name: drill ? DRILL_NAME : "grumble",
			compatibilityDate: "2025-09-02",
			compatibilityFlags: ["nodejs_compat"],
			entrypoint: "@tanstack/react-start/server-entry",
			observability: { enabled: true },
			// The live site's address (a Custom Domain on the mprathi.com zone; Cloudflare adds the DNS
			// record). The drill copy has no domain and answers on its workers.dev address instead.
			...(drill ? { workersDev: true } : { domains: ["grumble.mprathi.com"] }),
		},
	};
});
