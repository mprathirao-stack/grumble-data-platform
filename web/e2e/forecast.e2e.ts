import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The overview's forecast section, from the synthetic forecast in fixtures/site.json: the forecast is
// worse than the baseline overall (6% against 5%) and better a day ahead (3% against 4%).

test("the forecast shows its chart and its test against last week's numbers", async ({ page }) => {
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/#forecast");
	const section = page.locator("#forecast");
	await expect(section.getByRole("heading", { level: 2 })).toBeVisible();
	await expect(section.getByText("Complaints per day: recent counts and the forecast")).toBeVisible();
	const scores = section.getByRole("table", { name: /Forecast errors/ });
	await expect(scores.getByRole("columnheader", { name: "Weekly and yearly patterns (MSTL)" })).toBeVisible();
	await expect(scores.getByRole("row", { name: /Error, all days/ })).toContainText("6%");
	await expect(scores.getByRole("row", { name: /Error, all days/ })).toContainText("5%");
	await expect(section.getByText(/Overall the forecast was worse than repeating last week/)).toBeVisible();
	await expect(section.getByText(/A day ahead it was better than it/)).toBeVisible();
	await section.getByText("Show the numbers").first().click();
	await expect(section.getByRole("cell", { name: "still filling" }).first()).toBeVisible();
	const scan = await new AxeBuilder({ page }).include("#forecast").analyze();
	expect(scan.violations).toEqual([]);
});
