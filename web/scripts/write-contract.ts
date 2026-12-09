// Writes contracts/site.schema.json from the zod schema in src/lib/site-data.ts.
import { writeFileSync } from "node:fs";
import { z } from "zod";
import { SiteData } from "../src/lib/site-data";

const path = new URL("../../contracts/site.schema.json", import.meta.url);
writeFileSync(path, `${JSON.stringify(z.toJSONSchema(SiteData), null, "\t")}\n`);
console.log(`wrote ${path.pathname.split("/").slice(-2).join("/")}`);
