// Screenshots of Grumble's tables in OpenMetadata, for docs/lineage.md (#67). CI only: the
// openmetadata workflow starts OpenMetadata, loads the fixture build into it, then runs
//   bun scripts/openmetadata-screenshot.ts <out folder> <table FQN> <lineage table FQN> [URL]
// It signs in as the quickstart's default admin, the way OpenMetadata's own browser tests do.
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const [
	out = "shots",
	table = "grumble.warehouse.gold.dim_product",
	traced = "grumble.warehouse.gold.fct_complaints",
	url = "http://localhost:8585",
] = process.argv.slice(2);
mkdirSync(out, { recursive: true });

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, baseURL: url });
try {
	await page.goto("/signin", { waitUntil: "domcontentloaded" });
	await page.getByLabel(/email/i).fill("admin@open-metadata.org");
	await page.getByLabel(/password/i).fill("admin");
	await page.getByRole("button", { name: /^(sign in|log in)$/i }).click();
	await page.getByTestId("app-bar-item-my-data").waitFor({ timeout: 60_000 });

	// the table: description with its spec, owner, columns
	await page.goto(`/table/${encodeURIComponent(table)}`);
	await page.getByText("Spec").first().waitFor({ timeout: 60_000 });
	await page.waitForTimeout(2_000); // let the page finish drawing
	await page.screenshot({ path: join(out, "openmetadata-table.png") });

	// a table's lineage: the models and the lake table it was built from
	await page.goto(`/table/${encodeURIComponent(traced)}/lineage`);
	await page.locator(".react-flow__node").first().waitFor({ timeout: 60_000 });
	await page.waitForTimeout(3_000);
	await page.screenshot({ path: join(out, "openmetadata-lineage.png") });

	// the same, column by column: OpenMetadata's column-level layer
	await page.getByText("Data Asset Level").click();
	const columns = page.getByText("Column Level", { exact: true });
	const shown = await columns.waitFor({ timeout: 5_000 }).then(
		() => true,
		() => false,
	);
	if (shown) {
		await columns.click();
		await page.keyboard.press("Escape");
		await page.waitForTimeout(3_000);
		await page.screenshot({ path: join(out, "openmetadata-columns.png") });
	} else {
		console.log("no Column Level layer in this version: column screenshot skipped");
	}
} catch (error) {
	await page.screenshot({ path: join(out, "failed.png") });
	throw error;
} finally {
	await browser.close();
}
