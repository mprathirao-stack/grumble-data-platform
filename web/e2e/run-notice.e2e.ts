import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// The four cases set as a target in docs/prds/155.md.

const fixture = readFileSync(new URL("./fixtures/status.json", import.meta.url), "utf8");

async function withNewestRun(page: Page, status: "succeeded" | "failed", lastGoodHoursAgo: number) {
	const data = JSON.parse(fixture);
	const lastGood = new Date(Date.now() - lastGoodHoursAgo * 3_600_000).toISOString();
	data.objectives.freshness = { ...data.objectives.freshness, target_hours: 30, last_success_at: lastGood };
	data.runs[0].status = status;
	await page.route("**/data/status.json", (route) => route.fulfill({ json: data }));
	return new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(
		new Date(lastGood),
	);
}

const failed = (page: Page) => page.getByText("The newest daily update failed.");
const late = (page: Page) => page.getByText("The daily update is late.");

test("a failed run is said on the home page, with the data's date and a link", async ({ page }) => {
	const date = await withNewestRun(page, "failed", 25);
	await page.goto("/");
	const notice = page.getByRole("status").filter({ has: failed(page) });
	await expect(notice).toHaveText(
		`The newest daily update failed. The data here is from the last good one, on ${date}. See the status page.`,
	);
	await notice.getByRole("link", { name: "status page" }).click();
	await expect(page).toHaveURL(/\/status$/);
});

test("a run that never came is said too", async ({ page }) => {
	const date = await withNewestRun(page, "succeeded", 31);
	await page.goto("/");
	const notice = page.getByRole("status").filter({ has: late(page) });
	await expect(notice).toContainText(`The data here is from the last good one, on ${date}.`);
});

test("after a good run there is no notice, also while the next one is running", async ({ page }) => {
	await withNewestRun(page, "succeeded", 25);
	const loaded = page.waitForResponse("**/data/status.json");
	await page.goto("/");
	await loaded;
	await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
	await page.waitForTimeout(500);
	await expect(failed(page).or(late(page))).toHaveCount(0);
});

for (const [name, answer] of [
	["missing", { status: 404 }],
	["unreadable", { status: 200, body: "not json" }],
] as const) {
	test(`with a ${name} run history the home page works as before`, async ({ page }) => {
		await page.route("**/data/status.json", (route) => route.fulfill(answer));
		const loaded = page.waitForResponse("**/data/status.json");
		await page.goto("/");
		await loaded;
		await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
		await page.waitForTimeout(500);
		await expect(failed(page).or(late(page))).toHaveCount(0);
	});
}

for (const colorScheme of ["light", "dark"] as const) {
	test(`the notice is accessible and fits a phone (${colorScheme})`, async ({ page }) => {
		await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
		await page.setViewportSize({ width: 390, height: 844 });
		await withNewestRun(page, "failed", 25);
		await page.goto("/");
		await expect(failed(page)).toBeVisible();
		expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
		expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
	});
}
