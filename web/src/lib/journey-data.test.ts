import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { Journey, reshaped } from "./journey-data";

test("the sample file meets the contract and every example has a value per field", () => {
	const file = new URL("../../e2e/fixtures/journey.json", import.meta.url);
	const data = Journey.parse(JSON.parse(readFileSync(file, "utf8")));
	for (const e of data.examples) {
		expect(e.raw).toHaveLength(data.fields.length);
		if (e.cleaned) expect(e.cleaned).toHaveLength(data.fields.length);
	}
});

test("a field counts as reshaped when it was split or its value changed", () => {
	expect(reshaped("Web", [{ value: "Web" }])).toBe(false);
	expect(reshaped(null, [{ value: null }])).toBe(false);
	expect(reshaped("Yes", [{ value: "true" }])).toBe(true);
	expect(reshaped("60607", [{ value: "60607" }, { value: "606" }])).toBe(true);
});
