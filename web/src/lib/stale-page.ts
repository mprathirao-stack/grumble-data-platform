// A release renames the site's scripts. For a moment after one, a page can ask for a script that its
// server doesn't have: the page then looks finished, but no button works. Loading it again fixes it.

const TRIES = 3;
const WITHIN = 60_000; // ms: later than this, it is a new problem and gets its own tries

/** Loads the page again after a pause: 1, 2 and then 4 seconds. Returns false when the tries are used
 * up, or can't be counted because storage is blocked, so a page never reloads forever.
 * It is also inlined in <head> as a string, so it can't use anything from outside its own body. */
export function loadAgain(tries: number, within: number): boolean {
	try {
		const key = "stale-page";
		const last = JSON.parse(sessionStorage.getItem(key) || "null") as { n: number; at: number } | null;
		const n = last && Date.now() - last.at < within ? last.n : 0;
		if (n >= tries) return false;
		sessionStorage.setItem(key, JSON.stringify({ n: n + 1, at: Date.now() }));
		setTimeout(() => location.reload(), 1000 * 2 ** n);
		return true;
	} catch {
		return false;
	}
}

/** For a page whose own script is missing after React has started (the router's error page). */
export const retryPage = () => loadAgain(TRIES, WITHIN);

/** What Chrome, Firefox and Safari say when a page's script can't be loaded. */
export const isMissingScript = (error: unknown) =>
	error instanceof Error &&
	/dynamically imported module|Importing a module script failed/i.test(error.message);

/** Runs in <head>. Scripts are watched only until React has started: after that one can fail while
 * someone is typing, and the page must not reload under them. A stylesheet can fail before this runs,
 * so those are checked once, when the page has finished loading: a missing one is there but empty. */
export const stalePageScript = `(function(){var again=${loadAgain.toString()};var asked=false;function ask(){if(!asked){asked=true;again(${TRIES},${WITHIN})}}addEventListener("error",function(e){var t=e.target;if(t instanceof HTMLScriptElement&&t.src.indexOf(location.origin+"/")===0&&!document.documentElement.classList.contains("hydrated"))ask()},true);addEventListener("load",function(){document.querySelectorAll('link[rel="stylesheet"]').forEach(function(l){if(!l.sheet||!l.sheet.cssRules.length)ask()})})})()`;
