import { afterEach, beforeEach, expect, test } from "bun:test";
import { isMissingScript, loadAgain } from "./stale-page";

const real = { setTimeout: globalThis.setTimeout, now: Date.now };
let waits: number[] = [];
let now = 0;

beforeEach(() => {
	const kept = new Map<string, string>();
	waits = [];
	now = 1_000_000;
	Date.now = () => now;
	Object.assign(globalThis, {
		sessionStorage: {
			getItem: (k: string) => kept.get(k) ?? null,
			setItem: (k: string, v: string) => void kept.set(k, v),
		},
		setTimeout: (_: () => void, ms: number) => waits.push(ms),
	});
});
afterEach(() => {
	Date.now = real.now;
	globalThis.setTimeout = real.setTimeout;
	Reflect.deleteProperty(globalThis, "sessionStorage");
});

test("the page is loaded again three times, waiting longer each time, and then left alone", () => {
	expect([1, 2, 3, 4].map(() => loadAgain(3, 60_000))).toEqual([true, true, true, false]);
	expect(waits).toEqual([1000, 2000, 4000]);
	now += 60_001; // a later release gets its own tries
	expect(loadAgain(3, 60_000)).toBe(true);
});

test("without storage to count in, the page is never reloaded", () => {
	Reflect.deleteProperty(globalThis, "sessionStorage");
	expect(loadAgain(3, 60_000)).toBe(false);
	expect(waits).toEqual([]);
});

test("a missing script is told apart from other errors", () => {
	expect(isMissingScript(new TypeError("Failed to fetch dynamically imported module: /a.js"))).toBe(true);
	expect(isMissingScript(new TypeError("error loading dynamically imported module: /a.js"))).toBe(true);
	expect(isMissingScript(new TypeError("Importing a module script failed."))).toBe(true);
	expect(isMissingScript(new Error("x is not a function"))).toBe(false);
});
