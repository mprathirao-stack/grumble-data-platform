import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { z } from "zod";
import { SiteData } from "./site-data";

// The site's zod schema is the source of truth for site.json. Its JSON Schema is committed at
// contracts/site.schema.json, and the Python pipeline validates every file it publishes against it.
// If this test fails, regenerate the file with `bun run contract` and commit both sides together.
const committed = JSON.parse(
	readFileSync(new URL("../../../contracts/site.schema.json", import.meta.url), "utf8"),
);

test("the committed JSON Schema matches the site's zod schema", () => {
	expect(z.toJSONSchema(SiteData)).toEqual(committed);
});

test("the sample used by the browser tests passes the schema", () => {
	const sample = JSON.parse(readFileSync(new URL("../../e2e/fixtures/site.json", import.meta.url), "utf8"));
	expect(SiteData.safeParse(sample).success).toBe(true);
});
