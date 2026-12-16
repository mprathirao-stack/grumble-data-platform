import tailwindcss from "@tailwindcss/vite";
import viteReact from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The maintainer's approval desk as plain files for `grumble desk` to serve. Kept apart from the
// site's build, so nothing here can be deployed with it.
export default defineConfig({
	root: "private-desk",
	resolve: { tsconfigPaths: true },
	publicDir: false,
	plugins: [tailwindcss(), viteReact()],
	build: { outDir: "../dist/desk", emptyOutDir: true },
});
