import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { type BrowserContext, expect, test } from "@playwright/test";
import { placeFolder } from "./place";

// The SQL page loads DuckDB from the jsDelivr CDN. These tests answer the CDN's requests with the
// same files from the installed package, so they never depend on the network, and they can hold the
// download back or make it fail. The tables are the synthetic fixtures (Ada Lending, Rex Servicing).

const CDN = /^https:\/\/cdn\.jsdelivr\.net\/npm\/@duckdb\/duckdb-wasm@[^/]+\/dist\/(.+)$/;
const DIST = new URL("../node_modules/@duckdb/duckdb-wasm/dist/", import.meta.url);
const TYPES: Record<string, string> = { wasm: "application/wasm", js: "text/javascript" };

test.beforeAll(() => {
	placeFolder(
		new URL("./fixtures/tables/", import.meta.url),
		new URL("../public/data/tables/", import.meta.url),
	);
});

/** Serve the engine from the package; `gate` holds the download back until it resolves. */
async function serveEngine(context: BrowserContext, gate: Promise<void> = Promise.resolve()) {
	await context.route(CDN, async (route) => {
		await gate;
		const file = CDN.exec(route.request().url())?.[1] ?? "";
		await route.fulfill({
			body: readFileSync(new URL(file, DIST)),
			headers: { "content-type": TYPES[file.split(".").pop() ?? ""] ?? "application/octet-stream" },
		});
	});
}

async function runQuery(page: import("@playwright/test").Page, sql: string) {
	await page.getByLabel("SQL").fill(sql);
	await page.getByRole("button", { name: "Run", exact: true }).click();
}

test("a query runs on the published tables and its result downloads as CSV", async ({ page, context }) => {
	await serveEngine(context);
	await page.goto("/sql");
	await expect(page.getByText("Query engine ready.")).toBeVisible({ timeout: 30_000 });
	await runQuery(
		page,
		"select c.company_name, sum(m.complaints) as total from gold.agg_company_month m join dim_company c using (company_key) group by 1",
	);
	const result = page.getByRole("table", { name: "Query result" });
	await expect(result.getByRole("row")).toHaveCount(2); // the header and Ada Lending
	await expect(result.getByRole("cell", { name: "Ada Lending" })).toBeVisible();
	await expect(result.getByRole("cell", { name: "186" })).toBeVisible(); // 10 + 11 + ... + 21
	await expect(page.getByText(/^1 row in \d+ ms/)).toBeVisible();
	const download = page.waitForEvent("download");
	await page.getByRole("button", { name: "Download CSV" }).click();
	const file = await (await download).path();
	expect(readFileSync(file, "utf8")).toBe("company_name,total\r\nAda Lending,186\r\n");
	const scan = await new AxeBuilder({ page }).analyze();
	expect(scan.violations).toEqual([]);
});

test("a query asked for while the engine downloads runs once it is ready", async ({ page, context }) => {
	let release = () => {};
	await serveEngine(context, new Promise<void>((resolve) => (release = resolve)));
	await page.goto("/sql");
	await expect(page.getByText(/Downloading the query engine \(about [\d.]+ MB/)).toBeVisible();
	await expect(page.getByRole("progressbar", { name: "Query engine download" })).toBeVisible();
	await runQuery(page, "select state from us_states");
	await expect(page.getByRole("button", { name: "Will run when ready" })).toBeDisabled();
	release();
	await expect(
		page.getByRole("table", { name: "Query result" }).getByRole("cell", { name: "IL" }),
	).toBeVisible({
		timeout: 30_000,
	});
	await expect(page.getByRole("button", { name: "Run", exact: true })).toBeEnabled();
});

test("if the engine can't download, the page says so and Try again recovers", async ({ page, context }) => {
	let blocked = true;
	await context.route(CDN, async (route) => {
		if (blocked) return route.abort("internetdisconnected");
		return route.fallback();
	});
	await page.goto("/sql");
	const alert = page.getByRole("alert");
	await expect(alert).toContainText("The query engine didn't load.", { timeout: 30_000 });
	await expect(alert).not.toContainText("TypeError"); // a plain sentence, not the browser's error
	await expect(alert.getByRole("link", { name: /download the tables/ })).toHaveAttribute("href", "/tables");
	await expect(page.getByRole("button", { name: "Run", exact: true })).toBeDisabled();
	blocked = false;
	await serveEngine(context);
	await alert.getByRole("button", { name: "Try again" }).click();
	await expect(page.getByText("Query engine ready.")).toBeVisible({ timeout: 30_000 });
});

test("if only the engine file itself fails, the page still says so", async ({ page, context }) => {
	await context.route(CDN, async (route) => {
		if (route.request().url().endsWith(".wasm")) return route.fulfill({ status: 503, body: "busy" });
		const file = CDN.exec(route.request().url())?.[1] ?? "";
		return route.fulfill({
			body: readFileSync(new URL(file, DIST)),
			headers: { "content-type": "text/javascript" },
		});
	});
	await page.goto("/sql");
	await expect(page.getByRole("alert")).toContainText("The query engine didn't load.", { timeout: 30_000 });
	await expect(page.getByRole("alert").getByRole("button", { name: "Try again" })).toBeVisible();
});

test("a bad query shows DuckDB's error and the page keeps working", async ({ page, context }) => {
	await serveEngine(context);
	await page.goto("/sql");
	await expect(page.getByText("Query engine ready.")).toBeVisible({ timeout: 30_000 });
	await runQuery(page, "select * from no_such_table");
	await expect(page.getByRole("alert")).toContainText("no_such_table");
	await page.getByLabel("SQL").press("Control+Enter"); // the keyboard shortcut runs too
	await runQuery(page, "select 1 + 1 as two");
	await expect(
		page.getByRole("table", { name: "Query result" }).getByRole("cell", { name: "2", exact: true }),
	).toBeVisible();
});

test("no other page downloads the engine", async ({ page }) => {
	const cdn: string[] = [];
	page.on("request", (r) => {
		if (r.url().includes("jsdelivr") || r.url().includes("duckdb")) cdn.push(r.url());
	});
	for (const path of ["/", "/tables", "/companies", "/status"]) {
		await page.goto(path);
		await page.locator("html.hydrated").waitFor();
	}
	expect(cdn).toEqual([]);
});

test("the Data tabs switch between downloading and querying", async ({ page, context }) => {
	await serveEngine(context);
	await page.goto("/tables");
	await page.getByRole("navigation", { name: "Data" }).getByRole("link", { name: "Query with SQL" }).click();
	await expect(page).toHaveURL(/\/sql$/);
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("Query the tables with SQL");
	await expect(
		page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: /^Data/ }),
	).toHaveAttribute("aria-current", "page");
});

test("the editor suggests tables, their columns and SQL words, and colours the query", async ({
	page,
	context,
}) => {
	await serveEngine(context);
	await page.goto("/sql");
	const editor = page.locator(".cm-content");
	await expect(editor).toBeVisible();
	const list = page.getByRole("listbox");
	const write = async (sql: string) => {
		await editor.fill("");
		await editor.pressSequentially(sql, { delay: 15 });
	};

	await write("select * from dim_c");
	await expect(list.getByRole("option", { name: /^dim_company/ })).toBeVisible();
	await page.waitForTimeout(150); // the list ignores keys for a moment, so it can't surprise anyone
	await page.keyboard.press("Enter");
	await expect(editor).toHaveText("select * from dim_company");
	await editor.pressSequentially(" c where c.", { delay: 15 });
	await expect(list.getByRole("option", { name: /^company_name/ })).toBeVisible(); // by its short name
	expect((await new AxeBuilder({ page }).include("main").analyze()).violations).toEqual([]);
	await page.keyboard.press("Escape");
	await expect(list).toBeHidden();

	await write("select 1 from dim_company where company_n");
	await expect(list.getByRole("option", { name: /^company_name/ })).toBeVisible(); // without the table
	await write("sel");
	await expect(list.getByRole("option", { name: "select" })).toBeVisible();

	await write("select 'a' ");
	const colour = (text: string) =>
		editor.locator("span", { hasText: text }).evaluate((el) => getComputedStyle(el).color);
	expect(await colour("select")).not.toBe(await colour("'a'"));
	await page.keyboard.press("Tab"); // the keyboard can leave the editor
	await expect(page.getByRole("button", { name: "Run", exact: true })).toBeFocused();
});

test("without the editor, the plain text box still runs queries", async ({ page, context }) => {
	await serveEngine(context);
	await context.route(/sql-editor/, (route) => route.abort());
	await page.goto("/sql");
	await expect(page.getByText("Query engine ready.")).toBeVisible({ timeout: 30_000 });
	await expect(page.locator(".cm-content")).toHaveCount(0);
	await runQuery(page, "select 1 + 1 as two");
	await expect(
		page.getByRole("table", { name: "Query result" }).getByRole("cell", { name: "2", exact: true }),
	).toBeVisible();
});
