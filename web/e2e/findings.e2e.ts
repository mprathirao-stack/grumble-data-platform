import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// The report is a marimo export that needs files from a CDN. These tests answer with a small page that
// has the parts of one the site relies on: a scrolling #App, a toolbar, empty cells and the content.
const NOTEBOOK = `<!doctype html><html lang="en"><head><title>Notebook</title><style>
	html, body { height: 100%; margin: 0 } #App { height: 100%; overflow: auto }
	.dark { color: white } p { margin: 0 }
</style></head><body class="light light-theme"><div id="App"><div>bar</div><div>
	<div class="marimo-cell" style="height: 300px"></div>
	<button class="print:hidden">menu</button>
	<style>body:not(.show-code) .tray { display: none }</style>
	<div class="tray"><div class="cm-editor"><div class="cm-content" style="height: 500px">import duckdb</div></div></div>
	<h1>What the complaints show</h1><div style="height: 3000px">Text</div><p>The end</p>
</div></div></body></html>`;

const withReport = (page: Page) =>
	page.route("**/data/findings/", (route) => route.fulfill({ contentType: "text/html", body: NOTEBOOK }));

test("the report opens inside the site and scrolls with the page", async ({ page }) => {
	await withReport(page);
	await page.goto("/");
	await page.locator("html.hydrated").waitFor();
	const menu = page.getByRole("navigation", { name: "Pages" });
	await menu.getByRole("link", { name: "Findings" }).click();
	await expect(page).toHaveURL(/\/findings$/);
	await expect(menu.getByRole("link", { name: "Findings" })).toHaveAttribute("aria-current", "page");
	const report = page.frameLocator('iframe[title="Findings report"]');
	await expect(report.getByRole("heading", { name: "What the complaints show" })).toBeVisible();
	await expect(report.getByRole("button", { name: "menu" })).toBeHidden();
	await expect(report.locator(".marimo-cell")).toBeHidden();

	// on the page itself, not in a box of another colour
	const colours = await page
		.locator("iframe")
		.evaluate((f: HTMLIFrameElement) => [
			getComputedStyle(f.contentDocument?.body as HTMLElement).backgroundColor,
			getComputedStyle(document.body).backgroundColor,
		]);
	expect(colours[0]).toBe(colours[1]);

	// as tall as the notebook, so it has no scrollbar of its own
	const heights = () =>
		page.locator("iframe").evaluate((f: HTMLIFrameElement) => {
			const app = f.contentDocument?.querySelector("#App");
			return [f.clientHeight, app?.scrollHeight];
		});
	await expect.poll(async () => (await heights())[0]).toBeGreaterThan(3000);
	const [frame, inside] = await heights();
	expect(frame).toBe(inside);
	await page.locator("iframe").hover({ position: { x: 200, y: 100 } });
	await page.mouse.wheel(0, 1500);
	await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(1000);
	// the site's part of the page: what is inside the frame here is only a stand-in
	const scan = await new AxeBuilder({ page }).include("main").exclude("iframe").analyze();
	expect(scan.violations).toEqual([]);
});

test("the code behind the report can be shown and hidden", async ({ page }) => {
	await withReport(page);
	await page.goto("/findings");
	const code = page.frameLocator("iframe").getByText("import duckdb");
	const button = page.getByRole("button", { name: "Show the code" });
	await expect(button).toHaveAttribute("aria-pressed", "false");
	await expect(code).toBeHidden();
	const height = () => page.locator("iframe").evaluate((f) => f.clientHeight);
	const before = await height();
	await button.click();
	await expect(button).toHaveAttribute("aria-pressed", "true");
	await expect(code).toBeVisible();
	await expect(code).toHaveAttribute("aria-label", "Code");
	await expect.poll(height).toBe(before + 500); // the frame grows with it, and shrinks again
	await button.click();
	await expect(code).toBeHidden();
	await expect.poll(height).toBe(before);
});

test("the report follows the site's light or dark setting", async ({ page }) => {
	await withReport(page);
	await page.emulateMedia({ colorScheme: "dark" });
	await page.goto("/findings");
	const body = page.frameLocator("iframe").locator("body");
	await expect(body).toHaveClass(/dark-theme/);
	await page.getByRole("button", { name: /^Theme: system/ }).click(); // to light
	await expect(body).toHaveClass(/light-theme/);
	await expect(body).not.toHaveClass(/dark/);
});

test("before the report is published, the page says when it arrives", async ({ page }) => {
	await page.route("**/data/findings/", (route) => route.fulfill({ status: 404 }));
	await page.goto("/findings");
	await expect(page.getByText("The report arrives with the next daily run.")).toBeVisible();
	await expect(page.locator("iframe")).toHaveCount(0);
});
