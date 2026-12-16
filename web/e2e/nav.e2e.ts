import { expect, test } from "@playwright/test";
import { PAGES, SECTIONS } from "../src/lib/nav";

// a link may also carry a "Coming soon" badge while its data isn't published (coming-soon.e2e.ts)
const labels = PAGES.map((p) => new RegExp(`^${p.label}`));

// The header lists the pages; the home page's "On this page" row lists its sections.

test("the header lists the pages, marks the current one, and fits a small laptop window", async ({
	page,
}) => {
	await page.setViewportSize({ width: 1024, height: 800 });
	await page.goto("/companies");
	const nav = page.getByRole("navigation", { name: "Pages" });
	await expect(nav.getByRole("link")).toHaveText(labels);
	await expect(nav.getByRole("link", { name: /^Companies/ })).toHaveAttribute("aria-current", "page");
	await expect(nav.getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current", "page");
	// nothing wraps, overflows or sits under the logo
	const [scroll, client] = await nav.evaluate((n) => [n.scrollWidth, n.clientWidth]);
	expect(scroll).toBeLessThanOrEqual(client);
	const logo = await page.getByRole("link", { name: "Grumble" }).boundingBox();
	const first = await nav.getByRole("link").first().boundingBox();
	expect(logo && first && first.x >= logo.x + logo.width).toBe(true);
	for (const link of await nav.getByRole("link").all())
		expect((await link.boundingBox())?.height).toBeLessThan(30);
	await expect(page.getByRole("button", { name: /Theme/ })).toBeInViewport();
});

test("on a phone the menu button opens the pages and closes after choosing one", async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 800 });
	await page.goto("/");
	await page.locator("html.hydrated").waitFor();
	const button = page.getByRole("button", { name: "Open the menu" });
	await expect(button).toHaveAttribute("aria-expanded", "false");
	await button.click();
	const menu = page.locator("#phone-menu");
	await expect(menu.getByRole("link")).toHaveText(labels);
	await page.keyboard.press("Escape");
	await expect(menu).toBeHidden();
	await page.getByRole("button", { name: "Open the menu" }).click();
	await menu.getByRole("link", { name: "Status" }).click();
	await expect(page).toHaveURL(/\/status$/);
	await expect(menu).toBeHidden();
	await expect(page.getByRole("button", { name: "Open the menu" })).toHaveAttribute("aria-expanded", "false");
});

test("the home page lists its sections, and each link reaches its section", async ({ page }) => {
	await page.goto("/");
	const row = page.getByRole("navigation", { name: "On this page" });
	await expect(row.getByRole("link")).toHaveText(SECTIONS.map((s) => s.label));
	for (const s of SECTIONS) await expect(page.locator(`section#${s.id}`)).toHaveCount(1);
});

test("a section link from another page lands on the section once the charts are drawn", async ({ page }) => {
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/companies");
	await page.goto("/#changes"); // as a bookmark or a link from another page
	await page.locator("html.hydrated").waitFor();
	const header = await page.locator("header#top").boundingBox();
	await expect(async () => {
		const title = await page.locator("#changes h2").boundingBox();
		expect(title && header && title.y >= header.y + header.height).toBe(true);
		expect(title && title.y < 250).toBe(true);
	}).toPass({ timeout: 5000 });
});
