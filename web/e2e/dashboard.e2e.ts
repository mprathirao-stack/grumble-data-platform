import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// A tiny synthetic cube (Ada Lending in IL, Rex Servicing in TX, one grouped row), served in place
// of /data/dashboard/cube.json so the test never depends on local data.
const cube = readFileSync(new URL("./fixtures/dashboard/cube.json", import.meta.url), "utf8");

async function serveCube(page: Page) {
	await page.route("**/data/dashboard/cube.json", (route) =>
		route.fulfill({ status: 200, contentType: "application/json", body: cube }),
	);
	await page.emulateMedia({ reducedMotion: "reduce" });
}

const metric = (page: Page, label: string) =>
	page.getByRole("term").filter({ hasText: label }).locator("xpath=following-sibling::dd[1]");

test("the metrics follow the filters, and the filters live in the address", async ({ page }) => {
	await serveCube(page);
	await page.goto("/dashboard");
	await expect(metric(page, "Complaints")).toHaveText("1,000");
	await expect(metric(page, "Answered on time")).toHaveText("84%"); // 840 of 1,000, not a mean of rates
	await expect(page.getByText("answered within 15 days")).toBeVisible();
	await expect(metric(page, "About the credit bureaus")).toHaveText("40%");

	await page.getByLabel("State", { exact: true }).selectOption("IL");
	await expect(metric(page, "Complaints")).toHaveText("300");
	await expect(metric(page, "Answered on time")).toHaveText("96.7%");
	await page.getByLabel("From", { exact: true }).selectOption("2025");
	await expect(metric(page, "Complaints")).toHaveText("200");
	await expect(page).toHaveURL(/state=IL/);
	await expect(page).toHaveURL(/from=2025/);

	// a shared link opens on the same selection
	await page.reload();
	await expect(page.getByLabel("State", { exact: true })).toHaveValue("IL");
	await expect(metric(page, "Complaints")).toHaveText("200");

	await page.getByRole("link", { name: "Clear the filters" }).click();
	await expect(metric(page, "Complaints")).toHaveText("1,000");
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("a selection with no complaints says so", async ({ page }) => {
	await serveCube(page);
	await page.goto("/dashboard?company=REX%20SERVICING%20LLC&state=IL");
	await expect(page.getByText("No complaints match this selection.")).toBeVisible();
	await expect(metric(page, "Answered on time")).toHaveText("–");
});

test("a malformed link falls back to everything", async ({ page }) => {
	await serveCube(page);
	await page.goto("/dashboard?from=soon");
	await expect(metric(page, "Complaints")).toHaveText("1,000");
});

test("without data yet it says it is coming", async ({ page }) => {
	await page.route("**/data/dashboard/cube.json", (route) => route.fulfill({ status: 404, body: "" }));
	await page.goto("/dashboard");
	await expect(page.getByRole("status").filter({ hasText: "next daily run" })).toBeVisible();
});

test("the breakdowns show the numbers as a table too", async ({ page }) => {
	await serveCube(page);
	await page.goto("/dashboard");
	await page
		.getByRole("figure")
		.filter({ hasText: "Companies by number of complaints" })
		.getByText("Show the numbers")
		.click();
	await expect(page.getByRole("cell", { name: "Rex Servicing" })).toBeVisible();
});
