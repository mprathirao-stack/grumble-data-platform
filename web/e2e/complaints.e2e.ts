import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The complaints page (#158), on a small made-up sample.
const patterns = JSON.parse(readFileSync(new URL("./fixtures/patterns.json", import.meta.url), "utf8"));

test.beforeEach(async ({ page }) => {
	await page.route(/\/data\/patterns\.json$/, (route) => route.fulfill({ json: patterns }));
});

test("each kind shows its count, trend, relief and example, with credit reporting by itself", async ({
	page,
}) => {
	await page.goto("/complaints");
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("What people complain about");
	await expect(page.getByText("A complaint is one person's account")).toBeVisible();
	const products = page.getByRole("region", { name: "Banks, cards, loans and debt collection" });
	const credit = page.getByRole("region", { name: "Credit reporting" });
	await expect(products.locator("ol > li")).toHaveCount(2);
	await expect(credit.locator("ol > li")).toHaveCount(1);
	await expect(credit).toContainText("90% of all complaints");
	const first = products.locator("ol > li").first();
	await expect(first).toContainText("360");
	await expect(first).toContainText("60 in the latest 3 months, down from 120 in the 3 before");
	await expect(first).toContainText("25% of closed complaints ended in relief");
	await first.getByText("Show the numbers").click();
	await expect(first.getByRole("row")).toHaveCount(13);
});

test("an example is marked as made up beside its text, and a real case links to the CFPB", async ({
	page,
}) => {
	await page.goto("/complaints");
	const first = page.locator("ol > li", { hasText: "A debt they say isn't theirs" });
	const example = first.getByText("Made-up example").locator("..");
	await expect(example).toContainText("A debt collector wrote to Ada");
	const link = first.getByRole("link", { name: "CFPB action: Rex Servicing" });
	await expect(link).toHaveAttribute("href", /^https:\/\/www\.consumerfinance\.gov\//);
	await expect(first).toContainText("now lists it as expired, terminated or dismissed");
	// no approved example yet: nothing stands in for it
	const second = page.locator("ol > li", { hasText: "A transfer they say was a scam" });
	await expect(second.getByText("Made-up example")).toHaveCount(0);
});

for (const colorScheme of ["light", "dark"] as const)
	test(`the page is accessible and fits a phone (${colorScheme})`, async ({ page }) => {
		await page.emulateMedia({ reducedMotion: "reduce", colorScheme });
		await page.setViewportSize({ width: 375, height: 800 });
		await page.goto("/complaints");
		await expect(page.locator("ol > li")).toHaveCount(3);
		expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
		const [scroll, client] = await page.evaluate(() => [
			document.documentElement.scrollWidth,
			document.documentElement.clientWidth,
		]);
		expect(scroll).toBeLessThanOrEqual(client);
	});
