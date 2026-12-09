import { cloudflare } from "@cloudflare/vite-plugin";
import tailwindcss from "@tailwindcss/vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import viteReact from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
	resolve: { tsconfigPaths: true },
	// PORT lets a second copy run beside the first; normally it's 3000.
	server: { port: Number(process.env.PORT ?? 3000), strictPort: true },
	plugins: [
		// inspectorPort: where VS Code's debugger attaches to the server code (.vscode/launch.json).
		// Each project has its own, so two projects running at once don't take each other's.
		cloudflare({ viteEnvironment: { name: "ssr" }, inspectorPort: 9319 }),
		tailwindcss(),
		tanstackStart(),
		viteReact(),
	],
});
