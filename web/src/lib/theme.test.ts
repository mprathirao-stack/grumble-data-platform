import { describe, expect, it } from "bun:test";
import { isTheme, nextTheme } from "./theme";

describe("theme", () => {
	it("cycles light → dark → system → light", () => {
		expect(nextTheme("light")).toBe("dark");
		expect(nextTheme("dark")).toBe("system");
		expect(nextTheme("system")).toBe("light");
	});

	it("only accepts known themes", () => {
		expect(isTheme("dark")).toBe(true);
		expect(isTheme("purple")).toBe(false);
		expect(isTheme(null)).toBe(false);
	});
});
