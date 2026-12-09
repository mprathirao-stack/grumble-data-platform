import { defineConfig } from "cf/config";

// The Cloudflare side of the app: its name, runtime settings and what it's connected to
// (bindings). `bun run cf-types` regenerates the TypeScript types after a change here.
export default defineConfig({
	worker: {
		name: "grumble",
		compatibilityDate: "2025-09-02",
		compatibilityFlags: ["nodejs_compat"],
		entrypoint: "@tanstack/react-start/server-entry",
		observability: { enabled: true },
		// The live site's address (a Custom Domain on the mprathi.com zone; Cloudflare adds the DNS record).
		domains: ["grumble.mprathi.com"],
	},
});
