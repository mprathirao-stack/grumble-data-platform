import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The weekly reviews: one written by the model from the real week of 7 December 2026, and one made-up
// week whose text was held back and later corrected.
const reviews = JSON.parse(readFileSync(new URL("./fixtures/reviews.json", import.meta.url), "utf8"));

test.beforeEach(async ({ page }) => {
	await page.route(/\/data\/reviews\.json$/, (route) => route.fulfill({ json: reviews }));
});

test("a review shows its scorecard, its facts and that an AI wrote it", async ({ page }) => {
	await page.goto("/reviews");
	const weeks = page.getByRole("list", { name: "Weekly reviews" }).locator(":scope > li");
	await expect(weeks).toHaveCount(2);
	const written = weeks.filter({ hasText: "December 7 to December 13, 2026" });
	await expect(written).toContainText("Written by a local AI model");
	await expect(written.getByText("Pipeline runs that succeeded")).toBeVisible();
	await written.getByText("The facts this comes from").click();
	await expect(written.getByRole("link", { name: /^Source/ }).first()).toBeVisible();
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("a held-back review says so, keeps its scorecard and shows its correction", async ({ page }) => {
	await page.goto("/reviews");
	const held = page.getByRole("listitem").filter({ hasText: "was held back" });
	await expect(held.getByText("Needs a look").first()).toBeVisible();
	await expect(held).toContainText("Correction, 2026-12-22:");
	await expect(held).not.toContainText("Written by a local AI model");
	await expect(held.getByText(/^1 of|^\d of \d/).first()).toBeVisible();
});

test("the tabs lead to the AI quality page and the header marks the section", async ({ page }) => {
	await page.goto("/reviews");
	await page.getByRole("navigation", { name: "Review" }).getByRole("link", { name: "AI quality" }).click();
	await expect(page).toHaveURL(/\/quality$/);
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("How well the AI does each job");
});

test("with no review yet the page says when the first one comes", async ({ page }) => {
	await page.route(/\/data\/reviews\.json$/, (route) => route.fulfill({ json: { reviews: [] } }));
	await page.goto("/reviews");
	await expect(page.getByRole("status")).toContainText("The first review arrives after the next daily run.");
});
