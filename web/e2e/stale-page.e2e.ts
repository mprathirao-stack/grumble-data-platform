import { expect, type Page, test } from "@playwright/test";

// Right after a release a page can ask for a script that isn't there.

/** Answers 404 for the page's main script, on the first `pages` loads. Returns the number of loads. */
async function withoutMainScript(page: Page, pages: number) {
	const html = await (await page.request.get("/desk")).text();
	const main = /<script type="module"[^>]*src="([^"]+)"/.exec(html)?.[1];
	if (!main) throw new Error("the page has no main script");
	let loads = 0;
	await page.route("**/desk", (route) => {
		loads++;
		return route.continue();
	});
	await page.route(
		(url) => url.pathname + url.search === main.replaceAll("&amp;", "&"),
		(route) => (loads <= pages ? route.fulfill({ status: 404, body: "" }) : route.continue()),
	);
	return () => loads;
}

test("a page whose main script is missing loads itself again and then works", async ({ page }) => {
	const loads = await withoutMainScript(page, 2);
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor({ timeout: 15_000 });
	expect(loads()).toBe(3);
	await page.getByRole("button", { name: "Edit" }).click();
	await expect(page.getByLabel("Title")).toBeVisible();
});

test("a page whose main script never comes back stops after three tries", async ({ page }) => {
	const loads = await withoutMainScript(page, 99);
	await page.goto("/desk");
	await expect.poll(loads, { timeout: 15_000 }).toBe(4);
	await page.waitForTimeout(5000); // longer than the longest pause
	expect(loads()).toBe(4);
	await expect(page.getByRole("heading", { level: 1 })).toBeVisible(); // still there to read
});

test("a page without its styles loads itself again", async ({ page }) => {
	let missing = 1;
	await page.route(/styles[^/]*\.css/, (route) =>
		missing-- > 0 ? route.fulfill({ status: 404, body: "" }) : route.continue(),
	);
	await page.goto("/desk");
	await expect
		.poll(
			() =>
				page
					.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--brand"))
					.catch(() => ""), // asked while the page was loading again
			{ timeout: 15_000 },
		)
		.not.toBe("");
});

test("a page that loaded well is never loaded again", async ({ page }) => {
	let loads = 0;
	page.on("request", (request) => {
		if (request.isNavigationRequest()) loads++;
	});
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor();
	await page.waitForTimeout(2500); // longer than the first pause
	expect(loads).toBe(1);
});
