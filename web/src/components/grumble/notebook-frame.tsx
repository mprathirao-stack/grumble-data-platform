import { Code } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NotYet } from "#/components/grumble/coming-soon";
import { Button } from "#/components/ui/button";
import { cn } from "#/lib/utils";

const PATIENCE = 20_000; // ms before the page offers another way to read it

// What changes inside the notebook. The page scrolls, not the notebook: one that can still scroll would
// keep the mouse wheel. marimo's menu and floating outline are for a window of its own, its empty setup
// cells would leave a gap at the top, and the page around it already has margins.
const FITTED = `
	#App { overflow: hidden !important }
	body, #App { background: var(--site-page) !important }
	#App .marimo-cell { background: none !important }
	#App > div:last-child, #App > div:last-child > div { max-width: none !important; min-width: 0 !important; padding: 0 !important }
	#App [class*="print:hidden"], #App .marimo-cell:empty { display: none !important }
`;

/** A notebook exported by marimo, shown inside the page. The export scrolls in a box of its own, so the
 * frame is made as tall as what is in it and the whole page scrolls as one. That works because the
 * file is on this site: a page can't look inside a frame from somewhere else. */
export function NotebookFrame({ src, title }: { src: string; title: string }) {
	const frame = useRef<HTMLIFrameElement>(null);
	const [state, setState] = useState<"loading" | "ready" | "slow" | "missing">("loading");
	const [height, setHeight] = useState<number | null>(null);
	const [round, setRound] = useState(0);
	const [hasCode, setHasCode] = useState(false);
	const [code, setCode] = useState(false);

	// biome-ignore lint/correctness/useExhaustiveDependencies: a new round starts everything again
	useEffect(() => {
		let live = true;
		let watcher: ResizeObserver | undefined;
		// follow the site's light or dark setting, also when someone changes it
		const dress = () => {
			const body = frame.current?.contentDocument?.body;
			if (!frame.current || !body) return;
			const dark = document.documentElement.classList.contains("dark");
			for (const name of ["dark", "dark-theme"]) body.classList.toggle(name, dark);
			for (const name of ["light", "light-theme"]) body.classList.toggle(name, !dark);
			body.style.setProperty("--site-page", getComputedStyle(frame.current).backgroundColor);
		};
		const theme = new MutationObserver(dress);
		theme.observe(document.documentElement, { attributeFilter: ["class"] });
		setState("loading");
		fetch(src, { method: "HEAD" }).then(
			(r) => live && r.status === 404 && setState("missing"),
			() => {}, // no connection: the wait below says so
		);
		// the notebook draws itself some time after its file has loaded
		const started = Date.now();
		const look = setInterval(() => {
			const inside = frame.current?.contentDocument;
			const content = inside?.querySelector("h1") && inside.querySelector("#App")?.lastElementChild;
			if (inside && content) {
				clearInterval(look);
				const style = inside.createElement("style");
				style.textContent = FITTED;
				inside.head.appendChild(style);
				dress();
				const fit = () => {
					setHasCode(inside.querySelector(".cm-editor") !== null);
					// measured inside the scrolling box, so it can also become shorter
					const box = content.parentElement;
					if (box) setHeight(Math.ceil(content.getBoundingClientRect().bottom + box.scrollTop));
				};
				watcher = new ResizeObserver(fit);
				watcher.observe(content);
				fit();
				setState("ready");
			} else if (Date.now() - started > PATIENCE) setState((s) => (s === "loading" ? "slow" : s));
		}, 200);
		return () => {
			live = false;
			clearInterval(look);
			watcher?.disconnect();
			theme.disconnect();
		};
	}, [src, round]);

	// the notebook's own stylesheet (notebooks/findings.css) hides the code without this class
	useEffect(() => {
		const body = frame.current?.contentDocument?.body;
		if (state !== "ready" || !body) return;
		body.classList.toggle("show-code", code);
		// marimo leaves its code boxes without a name for screen readers
		for (const box of body.querySelectorAll(".cm-content")) box.setAttribute("aria-label", "Code");
	}, [code, state]);

	if (state === "missing") return <NotYet>The report arrives with the next daily run.</NotYet>;
	return (
		<>
			{state === "loading" && (
				<p role="status" className="text-muted-foreground">
					Loading the report…
				</p>
			)}
			{state === "slow" && (
				<div role="alert" className="rounded-2xl border bg-card p-5">
					<p className="font-semibold">The report is taking a long time to load.</p>
					<p className="mt-1 text-muted-foreground text-sm">
						It needs files from another site (jsDelivr), which may be blocked or slow here.
					</p>
					<Button className="mt-4" onClick={() => setRound((n) => n + 1)}>
						Try again
					</Button>
				</div>
			)}
			{state === "ready" && hasCode && (
				<Button variant="outline" className="mb-8" aria-pressed={code} onClick={() => setCode(!code)}>
					<Code aria-hidden="true" />
					Show the code
				</Button>
			)}
			<iframe
				key={round}
				ref={frame}
				src={src}
				title={title}
				style={{ height: height ?? undefined }}
				className={cn("block w-full bg-background", state !== "ready" && "invisible absolute h-[80vh]")}
			/>
		</>
	);
}
