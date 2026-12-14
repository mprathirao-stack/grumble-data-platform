import { useEffect, useState } from "react";
import type { z } from "zod";

type State<T> =
	| { status: "loading" }
	| { status: "missing" }
	| { status: "error"; message: string }
	| { status: "ready"; data: T };

/** Fetch a published JSON file and check it against its schema. A 404 is "missing", not an error. */
export function useJson<T>(url: string, schema: z.ZodType<T>): State<T> {
	const [state, setState] = useState<State<T>>({ status: "loading" });
	useEffect(() => {
		let cancelled = false;
		setState({ status: "loading" });
		fetch(url)
			.then(async (r) => {
				if (r.status === 404) return { status: "missing" } as const;
				if (!r.ok) throw new Error(`HTTP ${r.status}`);
				const parsed = schema.safeParse(await r.json());
				return parsed.success
					? ({ status: "ready", data: parsed.data } as const)
					: ({
							status: "error",
							message: "The published data doesn't match what this page expects.",
						} as const);
			})
			.then((next) => {
				if (!cancelled) setState(next);
			})
			.catch((e: unknown) => {
				if (!cancelled) setState({ status: "error", message: e instanceof Error ? e.message : String(e) });
			});
		return () => {
			cancelled = true;
		};
	}, [url, schema]);
	return state;
}
