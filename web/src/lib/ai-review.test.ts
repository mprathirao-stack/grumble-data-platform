import { expect, test } from "bun:test";
import { blamesTool, type Finding, mayLoad, seenOn } from "./ai-review";

const seen = new Map([["/status", '- heading "Daily runs"\n- text: Failed at check']]);
const finding = (page: string, saw: string): Finding => ({ kind: "problem", page, saw, text: "x" });

test("a finding counts only with words from a page the reviewer visited", () => {
	expect(seenOn(finding("/status", "Failed at check"), seen)).toBe(true);
	expect(seenOn(finding("/status", 'heading "Daily runs"'), seen)).toBe(true);
	expect(seenOn(finding("/status", "Everything is broken"), seen)).toBe(false);
	expect(seenOn(finding("/sql", "Failed at check"), seen)).toBe(false);
	expect(seenOn(finding("/status", "runs"), seen)).toBe(false); // one word shows too little
	expect(seenOn(finding("/status", ""), seen)).toBe(false);
});

test("a finding about a control the tool couldn't use is the tool's problem", () => {
	const about = (saw: string, text: string): Finding => ({ ...finding("/", saw), text });
	const failed = ["Daily pull:", "Show the numbers"];
	expect(blamesTool(about('link "Daily pull":', "It did not open."), failed)).toBe(true);
	expect(blamesTool(about("Responses on time", "The 'Show the numbers' group is stuck."), failed)).toBe(true);
	expect(blamesTool(about("Responses on time", "The chart has no title."), failed)).toBe(false);
	expect(blamesTool(about("Daily pulls", "Unclear."), failed)).toBe(false);
	expect(blamesTool(about("Daily pull", "Unclear."), [])).toBe(false);
});

test("a reviewer can read the site and its libraries, and nothing else", () => {
	const site = "https://example.com";
	const get = (url: string, isPage = false, method = "GET") => mayLoad({ url, method, isPage }, site);
	expect(get("https://example.com/sql", true)).toBe(true);
	expect(get("https://cdn.jsdelivr.net/npm/x.wasm")).toBe(true);
	expect(get("https://cdn.jsdelivr.net/npm/x.html", true)).toBe(false);
	expect(get("https://elsewhere.org/a.js")).toBe(false);
	expect(get("https://example.com/feedback", false, "POST")).toBe(false);
});
