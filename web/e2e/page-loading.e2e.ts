import { expect, type Page, test } from "@playwright/test";

// A page's code is fetched when its link is used. Until it arrives the old page stays on the screen.

/** Holds back the first request for the companies page's code until the returned function is called. */
async function holdCompanies(page: Page) {
	let release = () => {};
	const held = new Promise<void>((resolve) => {
		release = resolve;
	});
	let first = true;
	await page.route(/\/routes\/companies\/index\.tsx\?tsr-split/, async (route) => {
		if (first) {
			first = false;
			await held;
		}
		await route.continue().catch(() => undefined); // the page may have been left
	});
	return release;
}
const companies = (page: Page) =>
	page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: /^Companies/ });

test("a link whose page is slow to arrive says so until the page opens", async ({ page }) => {
	const release = await holdCompanies(page);
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor();
	await companies(page).click();
	await expect(page.getByText("Loading the page…")).toBeVisible();
	release();
	await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Companies/);
	await expect(page.getByText("Loading the page…")).toHaveCount(0);
});

test("a page that takes too long can be tried again", async ({ page }) => {
	await holdCompanies(page);
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor();
	await companies(page).click();
	const again = page.getByRole("button", { name: "Try again" });
	await expect(again).toBeVisible({ timeout: 12_000 });
	await again.click();
	await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Companies/);
});

test("the menu's pages are fetched ahead, so a later link needs nothing more", async ({ page }) => {
	const fetched = page.waitForResponse(/\/routes\/status\.tsx\?tsr-split/); // the menu's last page
	await page.goto("/desk");
	await fetched;
	await page.waitForLoadState("networkidle");
	await page.route(/tsr-split/, (route) => route.abort());
	await companies(page).click();
	await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Companies/);
});
