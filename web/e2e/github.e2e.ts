import { expect, test } from "@playwright/test";
import { onGitHub, REPO } from "../src/lib/repo";

test("the header and footer of every page link to the repository", async ({ page }) => {
	for (const path of ["/", "/journey", "/desk"]) {
		await page.goto(path);
		const icon = page.getByRole("banner").getByRole("link", { name: "Code on GitHub" });
		await expect(icon).toBeInViewport();
		await expect(icon).toHaveAttribute("href", REPO);
		await expect(page.getByRole("link", { name: "View the code on GitHub" })).toHaveAttribute("href", REPO);
	}
});

test("the home page features the repository, and each section links to its code", async ({ page }) => {
	await page.goto("/");
	await expect(page.getByRole("heading", { name: "The code is on GitHub" })).toBeVisible();
	await expect(page.getByRole("link", { name: "Open the repository" })).toHaveAttribute("href", REPO);
	await expect(
		page.locator("#forecast").getByRole("link", { name: "See the code on GitHub" }),
	).toHaveAttribute("href", onGitHub("forecast"));
});
