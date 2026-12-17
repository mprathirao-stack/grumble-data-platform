import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// Data that isn't published yet is badged "Coming soon" in the header, the On this page row and the
// empty sections. Each test answers the data requests itself, from the fixtures, so the result
// doesn't depend on which data files another test has put in place.

const site = JSON.parse(readFileSync(new URL("./fixtures/site.json", import.meta.url), "utf8"));

async function withoutNewData(page: Page) {
	await page.route(
		/\/data\/((companies|tables)\/index|dashboard\/cube|quality|reviews|patterns|journey)\.json$/,
		(route) => route.fulfill({ status: 404 }),
	);
	await page.route(/\/data\/site\.json$/, (route) =>
		route.fulfill({ json: { ...site, fair: null, before_enforcement: null, forecast: null } }),
	);
}

test("pages and sections without their data yet are badged Coming soon", async ({ page }) => {
	await page.emulateMedia({ reducedMotion: "reduce" });
	await withoutNewData(page);
	await page.setViewportSize({ width: 1024, height: 800 });
	await page.goto("/");
	const header = page.getByRole("navigation", { name: "Pages" });
	await expect(header.getByRole("link", { name: "Companies Coming soon" })).toBeVisible();
	await expect(header.getByRole("link", { name: "Data Coming soon" })).toBeVisible();
	await expect(header.getByRole("link", { name: "Dashboard Coming soon" })).toBeVisible();
	await expect(header.getByRole("link", { name: "Status", exact: true })).toBeVisible();
	const row = page.getByRole("navigation", { name: "On this page" });
	await expect(row.getByText("Coming soon")).toHaveCount(3);
	await expect(row.getByRole("link", { name: "Forecast Coming soon" })).toBeVisible();
	await expect(row.getByRole("link", { name: "Compare Coming soon" })).toBeVisible();
	await expect(row.getByRole("link", { name: "Enforcement Coming soon" })).toBeVisible();
	await expect(page.locator("#fair").getByRole("status")).toContainText("arrive with the next daily run");
	await expect(page.locator("#enforcement").getByRole("status")).toContainText("Coming soon");
	// the badges still fit at the narrowest width that shows the header links
	for (const width of [1024, 1280]) {
		await page.setViewportSize({ width, height: 800 });
		const [scroll, client] = await header.evaluate((n) => [n.scrollWidth, n.clientWidth]);
		expect(scroll, `header at ${width}px`).toBeLessThanOrEqual(client);
	}
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("a page whose data isn't published says when it arrives", async ({ page }) => {
	await withoutNewData(page);
	await page.goto("/tables");
	await expect(page.getByRole("status")).toContainText("Coming soon");
	await expect(page.getByRole("status")).toContainText("The tables arrive with the next daily run.");
});

test("once the data is published no badge is shown", async ({ page }) => {
	await page.route(/\/data\/site\.json$/, (route) => route.fulfill({ json: site }));
	await page.route(
		/\/data\/((companies|tables)\/index|dashboard\/cube|quality|reviews|patterns|journey)\.json$/,
		(route) =>
			route.fulfill({
				json: {
					companies: [],
					tables: [],
					not_published: [],
					features: [],
					not_scored: [],
					reviews: [],
					kinds: [],
				},
			}),
	);
	await page.goto("/");
	await page.locator("html.hydrated").waitFor();
	await expect(page.locator("#fair h2")).toBeVisible();
	await page.waitForTimeout(500);
	await expect(page.getByText("Coming soon")).toHaveCount(0);
});
