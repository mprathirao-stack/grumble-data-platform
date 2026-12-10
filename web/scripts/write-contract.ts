// Writes the data contracts in contracts/ from the zod schemas the site validates with:
// site.schema.json (src/lib/site-data.ts) and status.schema.json (src/lib/status-data.ts).
import { writeFileSync } from "node:fs";
import { z } from "zod";
import { SiteData } from "../src/lib/site-data";
import { StatusData } from "../src/lib/status-data";

for (const [name, schema] of [
	["site", SiteData],
	["status", StatusData],
] as const) {
	const path = new URL(`../../contracts/${name}.schema.json`, import.meta.url);
	writeFileSync(path, `${JSON.stringify(z.toJSONSchema(schema), null, "\t")}\n`);
	console.log(`wrote contracts/${name}.schema.json`);
}
