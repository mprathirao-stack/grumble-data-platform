import { type CSSProperties, useEffect } from "react";

declare module "react" {
	interface CSSProperties {
		/** Delay for the .rise / .reveal / .draw motion classes (see src/styles.css). */
		"--delay"?: string;
	}
}

/** Style for the i-th item of a staggered group: <div className="reveal" style={stagger(i)}>. */
export function stagger(index: number, stepMs = 90, startMs = 0): CSSProperties {
	return { "--delay": `${startMs + index * stepMs}ms` };
}

/**
 * Reveal every `.reveal` and `.draw` element as it scrolls into view. Call once in a page.
 * Until this runs nothing is hidden, so the page works without JavaScript. Elements added later
 * (for example charts that render once their data arrives) are picked up too.
 */
export function useReveal(): void {
	useEffect(() => {
		if (!("IntersectionObserver" in window)) return;
		document.documentElement.classList.add("motion-ready");
		const observer = new IntersectionObserver(
			(entries) => {
				for (const entry of entries) {
					if (entry.isIntersecting) {
						entry.target.classList.add("is-in");
						observer.unobserve(entry.target);
					}
				}
			},
			{ rootMargin: "0px 0px -8% 0px", threshold: 0.12 },
		);
		const watch = (root: Document | HTMLElement | SVGElement) => {
			for (const element of root.querySelectorAll(".reveal:not(.is-in), .draw:not(.is-in)")) {
				observer.observe(element);
			}
		};
		watch(document);
		// Observing an element twice is harmless, so a new subtree is simply scanned again.
		const mutations = new MutationObserver((records) => {
			for (const record of records) {
				for (const node of record.addedNodes) {
					// HTMLElement/SVGElement, not Element: the Workers types define a different Element.
					if (!(node instanceof HTMLElement || node instanceof SVGElement)) continue;
					if (node.matches(".reveal, .draw")) observer.observe(node);
					watch(node);
				}
			}
		});
		mutations.observe(document.body, { childList: true, subtree: true });
		return () => {
			mutations.disconnect();
			observer.disconnect();
		};
	}, []);
}
