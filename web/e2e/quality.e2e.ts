import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The AI quality page, on the scores the pipeline collects from evals/ (a saved copy).
const quality = JSON.parse(readFileSync(new URL("./fixtures/quality.json", import.meta.url), "utf8"));

test.beforeEach(async ({ page }) => {
	await page.route(/\/data\/quality\.json$/, (route) => route.fulfill({ json: quality }));
});

test("every job shows all its runs, its misses and what isn't scored", async ({ page }) => {
	await page.goto("/quality");
	const features = page.getByRole("list", { name: "Jobs the AI does" }).locator(":scope > li");
	await expect(features).toHaveCount(quality.features.length);
	const ask = features.filter({
		has: page.getByRole("heading", { name: "Answering questions about the data" }),
	});
	// the same test run three times: all three held-out scores are shown, the weakest included
	const heldOut = ask.getByRole("row").filter({ hasText: "Answered right" }).first();
	await expect(heldOut).toContainText("Held-out test");
	await expect(heldOut.getByRole("cell")).toContainText(["5 of 9", "7 of 9", "7 of 9", "Not tested"]);
	await ask.getByText(/^What it got wrong/).click();
	await expect(
		ask
			.getByRole("list", { name: /wrong answers/ })
			.getByRole("listitem")
			.first(),
	).toBeVisible();
	await expect(page.getByRole("heading", { name: "Not scored" })).toBeVisible();
	await expect(page.getByRole("region", { name: "The AI runs on the project's own machine" })).toContainText(
		"Qwen4-35B-A3B",
	);
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("on a phone the page doesn't scroll sideways", async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 800 });
	await page.goto("/quality");
	await expect(page.getByRole("list", { name: "Jobs the AI does" })).toBeVisible();
	const [scroll, client] = await page.evaluate(() => [
		document.documentElement.scrollWidth,
		document.documentElement.clientWidth,
	]);
	expect(scroll).toBeLessThanOrEqual(client);
});

test("the page counts what a person decided, when there are totals", async ({ page }) => {
	const kind = { waiting: 1, approved: 2, changed: 3, sent_back: 4 };
	await page.route(/\/data\/desk\.json$/, (route) =>
		route.fulfill({
			json: {
				kinds: [{ kind: "issue", label: "Draft issues", ...kind }],
				ai_reviewers: { waiting: 1, accepted: 5, rejected: 2, wrong: 3 },
			},
		}),
	);
	await page.goto("/quality");
	await expect(page.getByRole("row", { name: "Draft issues 1 2 3 4" })).toBeVisible();
	await expect(
		page.getByText("accepted 5 of their findings, rejected 2 and found 3 to be wrong"),
	).toBeVisible();
});
