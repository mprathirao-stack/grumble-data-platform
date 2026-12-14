import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The company pages use the synthetic fixtures (Ada Lending, Rex Servicing) unless real published company
// files are already there (local runs after `grumble publish`).
test.beforeAll(() => {
	const folder = new URL("../public/data/companies/", import.meta.url);
	if (existsSync(new URL("index.json", folder))) return;
	mkdirSync(folder, { recursive: true });
	for (const name of ["index.json", "ada-lending.json"]) {
		copyFileSync(new URL(`./fixtures/companies/${name}`, import.meta.url), new URL(name, folder));
	}
});

test("the company list filters by name and links to a company's page", async ({ page }) => {
	// reduced motion: nothing mid-fade when axe measures colour contrast at the end
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/companies");
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("Companies named in enforcement actions");
	const rows = page.getByRole("row");
	await expect(rows.nth(2)).toBeVisible(); // the header row and at least two companies
	const before = await rows.count();
	const first = page.getByRole("row").nth(1).getByRole("link");
	const name = (await first.textContent()) ?? "";
	await page.getByLabel("Find a company").fill(name.slice(0, 6));
	await expect(page.getByRole("link", { name })).toBeVisible();
	expect(await rows.count()).toBeLessThanOrEqual(before);
	await page.getByRole("link", { name }).click();
	await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
	await expect(page.getByText("Complaints, share and timely responses")).toBeVisible();
	await expect(page.getByRole("table", { name: "Enforcement actions" })).toBeVisible();
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("the company table shows when reached from another page", async ({ page }) => {
	// a long table must not wait on the scroll fade-in, which needs a share of it on screen
	await page.goto("/");
	await page.getByRole("link", { name: "Companies", exact: true }).first().click();
	await expect(page.getByRole("table")).toBeVisible();
	await expect(page.getByRole("table")).toHaveCSS("opacity", "1");
});

test("an unknown company gets the not-found page", async ({ page }) => {
	await page.goto("/companies/no-such-company");
	await expect(page.getByRole("heading", { name: "This page doesn't exist" })).toBeVisible();
});
