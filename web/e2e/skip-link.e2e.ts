import { expect, test } from "@playwright/test";

for (const path of ["/", "/dashboard", "/sql"]) {
	test(`the first Tab on ${path} offers to skip the menu`, async ({ page }) => {
		await page.goto(path);
		await page.locator("html.hydrated").waitFor();
		const skip = page.getByRole("link", { name: "Skip to content" });
		await expect(skip).not.toBeInViewport({ ratio: 1 });
		await page.keyboard.press("Tab");
		await expect(skip).toBeFocused();
		await expect(skip).toBeInViewport({ ratio: 1 });
		await page.keyboard.press("Enter");
		await expect(page.locator("main")).toBeFocused();
		// the next stop is past the menu
		await page.keyboard.press("Tab");
		expect(await page.evaluate(() => !!document.activeElement?.closest("header"))).toBe(false);
	});
}
