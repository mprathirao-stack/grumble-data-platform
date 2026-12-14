import { copyFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The download page uses the synthetic fixtures (Ada Lending, Rex Servicing), made by running the
// pipeline's table export (src/grumble/tables.py) on the tiny warehouse in tests/test_tables.py,
// unless real published tables are already there (local runs after `grumble publish`).
test.beforeAll(() => {
	const folder = new URL("../public/data/tables/", import.meta.url);
	if (existsSync(new URL("index.json", folder))) return;
	mkdirSync(folder, { recursive: true });
	const fixtures = new URL("./fixtures/tables/", import.meta.url);
	for (const name of readdirSync(fixtures)) copyFileSync(new URL(name, fixtures), new URL(name, folder));
});

test("each table has its row count, spec, columns and working downloads", async ({ page }) => {
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/tables");
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("Download the tables");
	const tables = page.getByRole("list", { name: "Tables" }).getByRole("listitem");
	await expect(tables.first()).toBeVisible();
	const company = tables.filter({ hasText: "dim_company" });
	await expect(company.getByText("2 rows")).toBeVisible();
	await expect(company.getByText("A company.")).toBeVisible();
	await company.getByText("3 columns").click();
	await expect(company.getByRole("cell", { name: "The name." })).toBeVisible();
	for (const name of ["Parquet", "CSV"]) {
		const link = company.getByRole("link", { name: new RegExp(`^${name} `) });
		const href = (await link.getAttribute("href")) ?? "";
		const response = await page.request.get(href);
		expect(response.ok(), href).toBe(true);
	}
	await expect(page.getByRole("heading", { name: "Not published here" })).toBeVisible();
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("the header links to the downloads", async ({ page }) => {
	await page.goto("/");
	await page
		.getByRole("navigation", { name: "Pages" })
		.getByRole("link", { name: "Data", exact: true })
		.first()
		.click();
	await expect(page).toHaveURL(/\/tables$/);
});
