import { expect, signIn, test } from "./support/test";

const SCREENS = [
    ["Search jobs", "/search", "Search jobs"],
    ["Unprocessed", "/unprocessed", "Unprocessed jobs"],
    ["Shortlist", "/shortlist", "Shortlist"],
    ["Applications", "/applications", "Applications"],
    ["Insights", "/insights", "Insights"],
    ["My details", "/profile", "My details"],
    ["Resume", "/resume", "Resume"],
    ["Companies", "/companies", "Companies"],
    ["Settings", "/settings", "Settings"],
    ["Pipeline", "/", "Pipeline"],
];

test("the sidebar reaches every screen without console errors", async ({ page, api, consoleErrors }) => {
    await signIn(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "Pipeline" })).toBeVisible();

    const sidebar = page.locator("aside");
    for (const [label, path, heading] of SCREENS) {
        await test.step(label, async () => {
            await sidebar.getByRole("link", { name: label }).click();
            await expect(page).toHaveURL(path);
            await expect(page.getByRole("heading", { level: 1, name: heading, exact: true })).toBeVisible();
        });
    }
    // Let the last screen's requests settle before judging the console.
    await page.waitForLoadState("networkidle");
    expect(consoleErrors).toEqual([]);
});
