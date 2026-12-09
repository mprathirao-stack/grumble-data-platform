import { createFileRoute } from "@tanstack/react-router";

/** GET /health — answers {"ok":true} so a check (or a person) can see the server is up. */
export const Route = createFileRoute("/health")({
	server: {
		handlers: {
			GET: () => Response.json({ ok: true }),
		},
	},
});
