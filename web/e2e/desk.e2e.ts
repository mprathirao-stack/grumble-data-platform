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
