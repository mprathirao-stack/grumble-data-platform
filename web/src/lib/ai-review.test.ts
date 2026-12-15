import { expect, test } from "bun:test";
import { type Finding, seenOn } from "./ai-review";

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
