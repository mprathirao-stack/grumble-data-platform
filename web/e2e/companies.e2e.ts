import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The company pages use the synthetic fixtures (Ada Lending, Rex Servicing) unless real published company
// files are already there (local runs after `grumble publish`).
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
	await expect(page.getByText("Complaints, share and timely responses", { exact: true })).toBeVisible();
	await expect(page.getByText("answers within 15 days")).toBeVisible();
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

test("a company page shows its written summary, labelled as written by an AI model", async ({ page }) => {
	// the fixture company's file has a summary; real published files may not
	const response = await page.request.get("/data/companies/ada-lending.json");
	test.skip(!response.ok() || (await response.json()).summary === null, "no summary in this data");
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/companies/ada-lending");
	const summary = page.getByRole("region", { name: "Summary" });
	await expect(summary).toBeVisible();
	await expect(summary).toContainText("1,679 complaints");
	await expect(summary).toContainText("written by a local AI model");
	await expect(summary).toContainText("not a finding about the company");
	await expect(summary).toContainText("named in 1 CFPB enforcement action");
	await expect(page.getByRole("columnheader", { name: "CFPB status" })).toBeVisible();
	await expect(page.getByRole("cell", { name: "Expired / Terminated / Dismissed" })).toBeVisible();
	await expect(page.getByText("may be shared or apply to another party")).toBeVisible();
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("an unknown company gets the not-found page", async ({ page }) => {
	await page.goto("/companies/no-such-company");
	await expect(page.getByRole("heading", { name: "This page doesn't exist" })).toBeVisible();
});
