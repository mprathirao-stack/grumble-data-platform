import { mkdirSync, readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { place } from "./place";

// The browser tests use the small sample built from the synthetic fixture (4 complaints), unless a real
// published file is already there (local runs after `grumble publish`).
test.beforeAll(() => {
	mkdirSync(new URL("../public/data/", import.meta.url), { recursive: true });
	for (const name of ["site.json", "status.json"]) {
		const target = new URL(`../public/data/${name}`, import.meta.url);
		place(new URL(`./fixtures/${name}`, import.meta.url), target);
	}
});

test("the home page shows the headline and the complaint count", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByRole("heading", { level: 1 })).toContainText("What consumers tell the CFPB");
	await expect(page.getByText("Complaints on record")).toBeVisible();
	await expect(page.getByText("Data tests")).toBeVisible(); // the pipeline panel rendered from site.json
});

test("link previews get a title, a description and an image that loads", async ({ page, request }) => {
	await page.goto("/");
	const meta = (property: string) => page.locator(`meta[property="${property}"]`).getAttribute("content");
	expect(await meta("og:title")).toBe("Grumble");
	expect(await meta("og:description")).toContain("CFPB");
	const image = await meta("og:image");
	expect(image).toBe("https://grumble.mprathi.com/social-preview.png");
	// the same file, served by this build
	const res = await request.get(new URL(image ?? "").pathname);
	expect(res.ok()).toBe(true);
	expect(res.headers()["content-type"]).toContain("image/png");
});

test("the enforcement section shows the year before and after, and lists the misses", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByRole("heading", { name: "Do complaints rise before the CFPB acts?" })).toBeVisible();
	await expect(page.getByText("The year before the action")).toBeVisible();
	await expect(page.getByText("1 of 2 had no rise in the year before.", { exact: false })).toBeVisible();
});

test("the fair comparisons map states and rank banks by size", async ({ page }) => {
	await page.goto("/#fair");
	await expect(page.getByRole("heading", { name: "Complaints scaled to size" })).toBeVisible();
	// the map starts without the credit bureaus; the button switches to all complaints
	const georgia = page.getByRole("listitem", { name: /^Georgia:/ });
	await expect(georgia).toHaveAccessibleName("Georgia: 532 complaints per 100,000 people");
	await page.getByRole("button", { name: "All complaints" }).click();
	await expect(page.getByRole("button", { name: "All complaints" })).toHaveAttribute("aria-pressed", "true");
	await expect(georgia).toHaveAccessibleName("Georgia: 3,779 complaints per 100,000 people");
	// bank names are tidied, and "The" moves to the front
	const banks = page.locator("figure").filter({ hasText: "Complaints per $1 billion of deposits" });
	await banks.getByText("Show the numbers").click();
	await expect(
		banks.getByRole("cell", { name: "Ada Savings Bank, N.A.", exact: true }).first(),
	).toBeVisible();
	await expect(banks.getByRole("cell", { name: "The Rex Trust Company", exact: true }).first()).toBeVisible();
});

test("every chart has a table view", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByText("Show the numbers").first()).toBeVisible();
	expect(await page.getByText("Show the numbers").count()).toBe(10);
});

test("charts fade in once scrolled to, even though they render after the data loads", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByText("Data tests")).toBeAttached();
	for (const figure of await page.locator("figure.reveal").all()) {
		await figure.scrollIntoViewIfNeeded();
		await expect(figure).toHaveCSS("opacity", "1");
	}
});

test("the history section compares two snapshots", async ({ page }) => {
	await page.goto("/");
	const section = page.locator("#changes");
	await expect(section.getByText("Nov 25, 2026").first()).toBeVisible();
	await expect(section.getByText("In progress", { exact: true }).first()).toBeVisible();
	await expect(section.getByText("Closed with explanation", { exact: true }).first()).toBeVisible();
	await expect(
		section.getByText("A new copy is stored each day the CFPB publishes one", { exact: false }),
	).toBeVisible();
});

test("with daily copies the history shows the newest and a drop-down of pairs", async ({ page }) => {
	// #32: copies are stored daily, so the section must stay short as they pile up
	await page.route("**/data/site.json", async (route) => {
		const site = await (await route.fetch()).json();
		const days = Array.from({ length: 12 }, (_, i) => `2026-12-${String(i + 1).padStart(2, "0")}`);
		site.history.snapshots = days.map((d) => ({ snapshot_date: d, complaints: 1000, source: "cfpb" }));
		const template = site.history.changes[0];
		site.history.changes = days
			.slice(1)
			.map((d, i) => ({ ...template, from_snapshot: days[i], to_snapshot: d }));
		await route.fulfill({ json: site });
	});
	await page.goto("/");
	const section = page.locator("#changes");
	await expect(section.getByText("The 8 newest of 12 stored copies", { exact: false })).toBeVisible();
	await expect(section.getByRole("list", { name: "Stored snapshots" }).getByRole("listitem")).toHaveCount(8);
	const picker = section.getByRole("combobox", { name: "Compare copies" });
	await expect(picker).toHaveValue("10");
	await picker.selectOption({ label: "Dec 1, 2026 → Dec 2, 2026" });
	await expect(picker).toHaveValue("0");
});

test("the daily pull is checked against the bulk file and shows arrival times", async ({ page }) => {
	await page.goto("/");
	const section = page.locator("#feed");
	await expect(section.getByText("In both sources")).toBeVisible();
	await expect(section.getByText("Dates that disagree")).toBeVisible();
	await expect(section.getByText("The CFPB reports its data as fresh")).toBeVisible();
	const map = section.getByRole("img", { name: /Heat map of complaints/ });
	await expect(map).toBeVisible();
	await expect(section.getByText("Busiest:")).toBeVisible();
	// every square names its hour in a tooltip (the first span in the row is the row label)
	await expect(map.locator("span").nth(1)).toHaveAttribute("title", /^Monday, 12 a\.m\. to 1 a\.m\.: about/);
});

test("the pipeline panel lists the lake's commits", async ({ page }) => {
	await page.goto("/");
	const section = page.locator("#pipeline");
	await expect(section.getByText("Iceberg table commits")).toBeVisible();
	await expect(section.getByText("Apache Iceberg v2", { exact: false })).toBeVisible();
	// the sample has two releases: the first stored in full, the next as its changes (#32)
	await expect(section.getByRole("cell", { name: /Dec 9, 2026/ })).toBeVisible();
	await expect(section.getByRole("cell", { name: /Nov 25, 2026/ })).toBeVisible();
	await expect(section.getByText("current", { exact: true })).toBeVisible();
	await expect(section.getByRole("cell", { name: "Full copy", exact: true })).toBeVisible();
	await expect(section.getByRole("cell", { name: "Changes", exact: true })).toBeVisible();
	await expect(section.getByRole("cell", { name: "13.3 MB" })).toBeVisible();
});

test("the header links to the findings report", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByRole("link", { name: "Findings" })).toHaveAttribute("href", "/data/findings/");
});

test("the status page shows the objectives and every recent run", async ({ page }) => {
	await page.goto("/status");
	await expect(page.getByRole("heading", { level: 1, name: "Data freshness and recent runs" })).toBeVisible();
	await expect(page.getByText("Fresh data")).toBeVisible();
	await expect(page.getByText("Runs that succeed")).toBeVisible();
	const rows = page.getByRole("table").getByRole("row");
	expect(await rows.count()).toBeGreaterThan(1);
	await expect(page.getByText("Failed at api")).toBeVisible();
});

test("a failed run's incident draft is labelled, closed at first, and shows its evidence", async ({
	page,
}) => {
	// reduced motion: nothing mid-fade when axe measures colour contrast at the end
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.goto("/status");
	const draft = page.locator("details", { hasText: "Likely cause (draft): source unavailable" });
	await expect(draft).toBeVisible();
	await expect(draft.getByText("Not yet confirmed by a person")).toBeHidden(); // closed by default
	await draft.getByText("Likely cause (draft)").click();
	await expect(draft.getByText("Drafted by a local AI model")).toBeVisible();
	await expect(draft.getByText("Not yet confirmed by a person")).toBeVisible();
	await expect(draft.getByText("What the logs show")).toBeVisible();
	const evidence = draft.getByRole("list", { name: "Evidence" }).first();
	await expect(evidence.getByText("503 Service Unavailable")).toBeVisible();
	await expect(page.locator("details", { hasText: "Likely cause (draft)" })).toHaveCount(1); // the failed run only
	const results = await new AxeBuilder({ page }).include("details").analyze(); // the page: see below
	expect(results.violations).toEqual([]);
});

test("an incident draft a person corrected shows their version first", async ({ page }) => {
	const status = JSON.parse(readFileSync(new URL("./fixtures/status.json", import.meta.url), "utf8"));
	const run = status.runs.find((r: { incident?: unknown }) => r.incident);
	run.incident.person = { decision: "changed", text: "Likely cause: a moved file\nThe address changed." };
	await page.route("**/data/status.json", (route) => route.fulfill({ json: status }));
	await page.goto("/status");
	const summary = page.getByText("Likely cause (checked by a person): a moved file");
	await summary.click();
	const draft = page.locator("details", { has: summary });
	await expect(draft.getByText("The address changed.")).toBeVisible();
	await expect(draft.getByText("The model's draft")).toBeVisible();
	await expect(draft).not.toContainText("Not yet confirmed");
});

test("while the CFPB's bulk file is missing, the status page says so and until when", async ({ page }) => {
	const fixture = JSON.parse(readFileSync(new URL("./fixtures/status.json", import.meta.url), "utf8"));
	const outage = {
		since: "2026-12-15T11:30:00+00:00",
		last_checked: "2026-12-16T11:31:02+00:00",
		error: "HTTP 404 from https://files.consumerfinance.gov/ccdb/complaints.csv.zip",
		grace_days: 7,
	};
	await page.route("**/data/status.json", (route) =>
		route.fulfill({
			status: 200,
			contentType: "application/json",
			body: JSON.stringify({ ...fixture, bulk_outage: outage }),
		}),
	);
	await page.goto("/status");
	const note = page.getByRole("status").filter({ hasText: "bulk file has been unavailable" });
	await expect(note).toContainText("unavailable since Dec 15, 2026");
	await expect(note).toContainText("still missing after Dec 22, 2026");
	await expect(note).toContainText("HTTP 404");
});

test("without an outage the status page shows no notice", async ({ page }) => {
	await page.goto("/status");
	await expect(page.getByText("Recent runs").first()).toBeVisible();
	await expect(page.getByText("bulk file has been unavailable")).toHaveCount(0);
});

test("the status page shows each run's time and disk use", async ({ page }) => {
	await page.goto("/status");
	const card = page.locator("figure", { hasText: "Time and disk per run" });
	await expect(card).toBeVisible();
	await card.getByText("Show the numbers").click();
	const table = card.getByRole("table");
	await expect(table.getByRole("columnheader", { name: "Data folder" })).toBeVisible();
	await expect(table.getByText("6.5 GB")).toBeVisible(); // the newest run, measured
	await expect(table.getByText("not recorded").first()).toBeVisible(); // an older run
});

test("the header links to the status page", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByRole("link", { name: "Status" })).toHaveAttribute("href", "/status");
});

test("the header stays on screen and a section link lands below it", async ({ page }) => {
	await page.setViewportSize({ width: 1280, height: 800 });
	await page.goto("/");
	await page.locator("html.hydrated").waitFor();
	await page
		.getByRole("navigation", { name: "On this page" })
		.getByRole("link", { name: "Pipeline" })
		.click();
	await expect(page).toHaveURL(/#pipeline$/);
	const header = page.locator("header#top");
	await expect(header).toBeInViewport();
	const bar = await header.boundingBox();
	const title = await page.locator("#pipeline h2").boundingBox();
	expect(bar?.y).toBe(0);
	expect(title && bar && title.y >= bar.y + bar.height).toBe(true); // the section title isn't hidden under it
});

test("the theme button reaches dark mode", async ({ page }) => {
	await page.goto("/");
	await page.locator("html.hydrated").waitFor(); // React is running, so the button works
	const toggle = page.getByRole("button", { name: /Theme/ });
	// light → dark → system: at most two clicks from any starting point
	for (let i = 0; i < 3 && !(await page.locator("html.dark").count()); i++) await toggle.click();
	await expect(page.locator("html")).toHaveClass(/dark/);
});

test("an unknown address shows the not-found page", async ({ page }) => {
	await page.goto("/no-such-page");
	await expect(page.getByRole("heading", { level: 1 })).toHaveText("This page doesn't exist");
	await page.getByRole("link", { name: "Back to the home page" }).click();
	await expect(page).toHaveURL("/");
});

for (const [path, ready, colorScheme] of [
	["/", "Data tests", "light"],
	["/", "Data tests", "dark"],
	["/status", "Recent runs", "light"],
	["/status", "Recent runs", "dark"],
] as const) {
	test(`no accessibility problems axe can find on ${path} (${colorScheme})`, async ({ page }) => {
		// Reduced motion: nothing mid-animation or waiting to reveal, so colours measure true.
		await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
		await page.goto(path);
		await expect(page.getByText(ready)).toBeVisible();
		const results = await new AxeBuilder({ page }).analyze();
		expect(results.violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(" ")}`))).toEqual(
			[],
		);
	});
}

test("the home page renders without React errors", async ({ page }) => {
	const errors: string[] = [];
	page.on("console", (m) => {
		if (m.type() === "error") errors.push(m.text());
	});
	await page.goto("/");
	await page.locator("html.hydrated").waitFor();
	await expect(page.locator("#pipeline h2")).toBeVisible();
	await page.waitForTimeout(500);
	expect(errors.filter((e) => /same key|unique "key"/i.test(e))).toEqual([]);
});
