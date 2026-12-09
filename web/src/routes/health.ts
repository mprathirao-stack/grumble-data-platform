import { createFileRoute } from "@tanstack/react-router";
// Loads TanStack Start's types, which add the `server` option used below to route definitions.
import type {} from "@tanstack/react-start";

/** GET /health — answers {"ok":true} so a check (or a person) can see the server is up. */
export const Route = createFileRoute("/health")({
	server: {
		handlers: {
			GET: () => Response.json({ ok: true }),
		},
	},
});
