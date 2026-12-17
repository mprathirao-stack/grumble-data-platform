import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The raw-to-finished page, on two made-up complaints (Ada Lending, Rex Credit Bureau).
const journey = JSON.parse(readFileSync(new URL("./fixtures/journey.json", import.meta.url), "utf8"));

test.beforeEach(async ({ page }) => {
	await page.route(/\/data\/journey\.json$/, (route) => route.fulfill({ json: journey }));
	await page.emulateMedia({ reducedMotion: "reduce" });
});

test("a complaint is shown as published, after cleaning, and in the number that counts it", async ({
	page,
}) => {
	await page.goto("/journey");
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("From raw to finished");
	await expect(page.getByRole("region", { name: "The original line" })).toContainText(
		journey.examples[0].line,
	);
	const row = page.getByRole("row", { name: /^Tags/ });
	await expect(row).toContainText("Older American, Servicemember");
	await expect(row).toContainText("is_older_american");
	await expect(row).toContainText("(changed)");
	await expect(page.getByRole("row", { name: /^Submitted via/ })).not.toContainText("(changed)");
	await expect(page.getByText("1 of 20")).toBeVisible();
	await expect(page.getByRole("heading", { name: "The same steps for the whole file" })).toBeVisible();
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("choosing the removed complaint says it is no longer counted", async ({ page }) => {
	await page.goto("/journey");
	await page.locator("html.hydrated").waitFor();
	await page.getByText("A complaint that was removed").click();
	await expect(page.getByRole("radio", { name: "A complaint that was removed" })).toBeChecked();
	await expect(page.getByRole("heading", { name: "Not in the cleaned table" })).toBeVisible();
	await expect(page.getByRole("heading", { name: "Grouped and counted" })).toHaveCount(0);
	await expect(page.getByText("Gone from every copy after Dec 16, 2026.")).toBeVisible();
});

test("on a phone only the wide tables scroll sideways", async ({ page }) => {
	await page.setViewportSize({ width: 375, height: 800 });
	await page.goto("/journey");
	await expect(page.getByRole("region", { name: "The original line" })).toBeVisible();
	const [scroll, client] = await page.evaluate(() => [
		document.documentElement.scrollWidth,
		document.documentElement.clientWidth,
	]);
	expect(scroll).toBeLessThanOrEqual(client);
});
