import { createFileRoute } from "@tanstack/react-router";
// Loads TanStack Start's types, which add the `server` option used below to route definitions.
import type {} from "@tanstack/react-start";
import { receive } from "#/lib/feedback";

/** POST /feedback: saves one answer to "Was this page useful?". */
export const Route = createFileRoute("/feedback")({
	server: {
		handlers: {
			POST: async ({ request }) => {
				// imported here because the browser's copy of the routes has no such module
				const { env } = await import("cloudflare:workers");
				return receive(request, env.FEEDBACK);
			},
		},
	},
});
