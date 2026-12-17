// Writes the data contracts in contracts/ from the zod schemas the site validates with:
// site.schema.json (src/lib/site-data.ts), status.schema.json (src/lib/status-data.ts), and
// company-index.schema.json and company.schema.json (src/lib/company-data.ts), and
// table-index.schema.json (src/lib/table-data.ts), and dashboard-cube.schema.json
// (src/lib/dashboard-data.ts), and quality.schema.json (src/lib/quality-data.ts), and reviews.schema.json (src/lib/review-data.ts); and
// desk.schema.json (src/lib/desk-data.ts), and patterns.schema.json (src/lib/pattern-data.ts), and journey.schema.json (src/lib/journey-data.ts).
import { writeFileSync } from "node:fs";
import { z } from "zod";
import { Company, CompanyIndex } from "../src/lib/company-data";
import { Cube } from "../src/lib/dashboard-data";
import { Desk } from "../src/lib/desk-data";
import { Journey } from "../src/lib/journey-data";
import { Patterns } from "../src/lib/pattern-data";
import { Quality } from "../src/lib/quality-data";
import { Reviews } from "../src/lib/review-data";
import { SiteData } from "../src/lib/site-data";
import { StatusData } from "../src/lib/status-data";
import { TableIndex } from "../src/lib/table-data";

for (const [name, schema] of [
	["site", SiteData],
	["status", StatusData],
	["company-index", CompanyIndex],
	["company", Company],
	["table-index", TableIndex],
	["dashboard-cube", Cube],
	["quality", Quality],
	["reviews", Reviews],
	["desk", Desk],
	["patterns", Patterns],
	["journey", Journey],
] as const) {
	const path = new URL(`../../contracts/${name}.schema.json`, import.meta.url);
	writeFileSync(path, `${JSON.stringify(z.toJSONSchema(schema), null, "\t")}\n`);
	console.log(`wrote contracts/${name}.schema.json`);
}
