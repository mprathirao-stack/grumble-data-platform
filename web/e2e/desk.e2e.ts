import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("a visitor fixes, sends back and approves the examples, and nothing is sent", async ({ page }) => {
	const sent: string[] = [];
	page.on("request", (r) => r.postData() !== null && sent.push(r.url()));
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor();
	const list = page.getByRole("navigation", { name: "Drafts" });
	await expect(list.getByText("4 of 4 waiting")).toBeVisible();

	// the first draft disagrees with its evidence
	await expect(page.getByText("Does the evidence support the cause the AI gives?")).toBeVisible();
	await expect(page.getByText("The draft is wrong.")).toHaveCount(0); // told only after deciding
	await expect(page.getByRole("region", { name: "Evidence" })).toContainText("404 Not Found");
	await expect(page.getByLabel(/^Reason/)).toHaveCount(0); // asked for only when it is needed
	await page.getByRole("button", { name: "Send back…" }).click();
	await page.getByRole("button", { name: "Send back" }).click();
	await expect(page.getByRole("alert")).toContainText("wrong or just not wanted");
	await page.getByRole("button", { name: "Cancel" }).click();
	await page.getByRole("button", { name: "Edit" }).click();
	await expect(page.getByLabel("Title")).toBeFocused();
	await page.getByLabel("Title").fill("Likely cause: the file had moved");
	const changes = page.getByRole("region", { name: "Your changes" });
	await expect(changes.locator("del").first()).toHaveText("disk was full");
	await page.getByRole("button", { name: "Save my fix and approve" }).click();
	await expect(page.getByRole("alert")).toContainText("Give a reason");

	// looking at another draft doesn't lose the fix
	await page.getByRole("button", { name: "Next draft" }).click();
	await expect(page.getByText("Draft 2 of 4")).toBeVisible();
	await page.getByRole("button", { name: "Previous draft" }).click();
	await expect(page.getByLabel("Title")).toHaveValue("Likely cause: the file had moved");

	await page.getByLabel(/^Reason/).fill("The log says 404");
	await page.getByRole("button", { name: "Save my fix and approve" }).click();
	await expect(page.getByRole("status")).toContainText("Fixed and approved");
	await expect(page.getByRole("status")).toContainText("status page now shows this wording");
	await expect(page.getByRole("status")).toContainText("Your decision fits the evidence.");

	await page.getByRole("button", { name: "Next waiting draft" }).click();
	await page.getByRole("button", { name: "Send back…" }).click();
	await page.getByLabel("It is wrong").check();
	await page.getByLabel(/^Reason/).fill("Nothing supports 90%");
	await page.getByRole("button", { name: "Send back" }).click();
	await expect(page.getByRole("status")).toContainText("Sent back");
	await page.getByRole("button", { name: "Next waiting draft" }).click();
	await page.getByRole("button", { name: "Approve", exact: true }).click();
	await expect(list.getByText("1 of 4 waiting")).toBeVisible();

	await page.reload(); // kept in this browser
	await expect(list.getByText("1 of 4 waiting")).toBeVisible();
	await page.locator("html.hydrated").waitFor();
	await page.getByRole("button", { name: "Start the examples again" }).click();
	await expect(list.getByText("4 of 4 waiting")).toBeVisible();
	expect(sent).toEqual([]);
});

test("an approval the evidence doesn't support is pointed out", async ({ page }) => {
	await page.goto("/desk");
	await page.locator("html.hydrated").waitFor();
	await page.getByRole("button", { name: "Approve", exact: true }).click();
	await expect(page.getByRole("status")).toContainText("Look at the evidence again.");
	await expect(page.getByRole("status")).toContainText("412 GB free");
});

test("the desk page shows a real example and the real counts", async ({ page }) => {
	const kind = (name: string, approved: number, changed: number, sent_back: number) => ({
		kind: name,
		label: name,
		waiting: 0,
		approved,
		changed,
		sent_back,
	});
	const kinds = [kind("prd", 1, 4, 0), kind("issue", 0, 1, 2), kind("example", 9, 9, 9)];
	await page.route("**/data/desk.json", (r) => r.fulfill({ json: { kinds, ai_reviewers: null } }));
	await page.goto("/desk");
	const story = page.getByRole("region", { name: "A real example, from problem to fix" });
	await expect(story.getByRole("link", { name: "became a task" })).toHaveAttribute("href", /issues\/149$/);
	const points = page.getByRole("region", { name: "Where AI helps manage the project" });
	await expect(points).toContainText("changed or sent back 7 of 8 drafts"); // made-up examples aside
	await expect(points).toContainText("1 changed first, 2 sent back");
	await expect(points).toContainText("No decisions yet");
});

for (const width of [390, 1280])
	test(`the desk is accessible and fits a ${width}px window`, async ({ page }) => {
		await page.setViewportSize({ width, height: 900 });
		await page.goto("/desk");
		await expect(page.getByRole("navigation", { name: "Drafts" })).toBeVisible();
		const accessible = async () =>
			expect((await new AxeBuilder({ page }).include("main").analyze()).violations).toEqual([]);
		await page.locator("html.hydrated").waitFor();
		if (width < 1024) await page.getByRole("button", { name: "Show the list" }).click();
		await accessible();
		await page.getByRole("button", { name: /Add a link back/ }).click(); // the code change
		// the buttons stay in view however long the draft is
		await expect(page.getByRole("button", { name: "Approve", exact: true })).toBeInViewport();
		await page.getByRole("button", { name: "Edit" }).click();
		await page.getByLabel("Title").fill("Add a way back to the site");
		await accessible();
		await page.getByRole("button", { name: "Cancel" }).click();
		await page.getByRole("button", { name: "Send back…" }).click();
		await accessible();
		const [scroll, client] = await page.evaluate(() => [
			document.documentElement.scrollWidth,
			document.documentElement.clientWidth,
		]);
		expect(scroll).toBeLessThanOrEqual(client ?? 0);
	});
