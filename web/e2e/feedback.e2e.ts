import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, test } from "@playwright/test";

/** Click Yes or No until it answers: a click before the page's code has loaded does nothing. */
async function choose(form: Locator, name: "Yes" | "No") {
	const button = form.getByRole("button", { name });
	await expect(async () => {
		await button.click();
		await expect(button).toHaveAttribute("aria-pressed", "true", { timeout: 500 });
	}).toPass();
}

test("a reader answers with a comment, and the form starts again on the next page", async ({ page }) => {
	const sent: unknown[] = [];
	await page.route("**/feedback", (route) => {
		sent.push(route.request().postDataJSON());
		return route.fulfill({ status: 201, json: { message: "Saved." } });
	});
	await page.goto("/status");
	const form = page.getByRole("region", { name: "Feedback on this page" });
	await expect(form.getByRole("button", { name: "Send" })).toHaveCount(0); // after yes or no only
	await choose(form, "No");
	await form.getByLabel("What was confusing or missing?").fill("Which time zone is this?");
	const results = await new AxeBuilder({ page })
		.include('section[aria-label="Feedback on this page"]')
		.analyze();
	expect(results.violations).toEqual([]);
	await form.getByRole("button", { name: "Send" }).click();
	await expect(form.getByRole("status")).toHaveText("Thank you. Your answer was saved.");
	expect(sent).toEqual([{ page: "/status", useful: false, comment: "Which time zone is this?" }]);
	await page.getByRole("link", { name: "Overview" }).first().click();
	await expect(form.getByText("Was this page useful?")).toBeVisible();
});

test("when an answer can't be saved, the reader is told and keeps the comment", async ({ page }) => {
	await page.route("**/feedback", (route) =>
		route.fulfill({ status: 429, json: { message: "Today's limit for answers is reached." } }),
	);
	await page.goto("/status");
	const form = page.getByRole("region", { name: "Feedback on this page" });
	await choose(form, "Yes");
	await form.getByLabel("What was confusing or missing?").fill("Keep this");
	await form.getByRole("button", { name: "Send" }).click();
	await expect(form.getByRole("alert")).toContainText("limit for answers is reached");
	await expect(form.getByLabel("What was confusing or missing?")).toHaveValue("Keep this");
});

test("the real server refuses another site's answer", async ({ request }) => {
	const response = await request.post("/feedback", {
		headers: { origin: "https://other.example" },
		data: { page: "/", useful: true },
	});
	expect(response.status()).toBe(403);
});
