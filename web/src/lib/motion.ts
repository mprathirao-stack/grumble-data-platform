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
 * Until this runs nothing is hidden, so the page works without JavaScript.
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
		for (const element of document.querySelectorAll(".reveal, .draw")) observer.observe(element);
		return () => observer.disconnect();
	}, []);
}
