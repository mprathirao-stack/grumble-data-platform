import { expect, test } from "bun:test";
import { isCurrent } from "./nav";

test("the overview is current only on the home page", () => {
	expect(isCurrent("/", "/")).toBe(true);
	expect(isCurrent("/", "/companies")).toBe(false);
});

test("a page is current on itself and its subpages, not on a page that shares its start", () => {
	expect(isCurrent("/companies", "/companies")).toBe(true);
	expect(isCurrent("/companies", "/companies/ada-lending")).toBe(true);
	expect(isCurrent("/status", "/statusboard")).toBe(false);
	expect(isCurrent("/data/findings/", "/data/findings/")).toBe(true);
});
