import { expect, signIn, test } from "./support/test";

const DOWN = { detail: "Database unavailable" };

test.beforeEach(async ({ page }) => {
    await signIn(page);
});

test("pipeline shows a server error in place", async ({ page, api }) => {
    api.reply("GET", "/application/board", 500, DOWN);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "Pipeline" })).toBeVisible();
    await expect(page.getByText("Database unavailable")).toBeVisible();
});

test("shortlist shows a server error in place", async ({ page, api }) => {
    api.reply("GET", "/application/shortlist", 500, DOWN);
    await page.goto("/shortlist");
    await expect(page.getByRole("heading", { level: 1, name: "Shortlist" })).toBeVisible();
    await expect(page.getByText("Database unavailable")).toBeVisible();
});

test("search shows a server error in place", async ({ page, api }) => {
    api.reply("POST", "/job/search", 500, DOWN);
    await page.goto("/search");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText("Database unavailable")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Search jobs" })).toBeVisible();
});

test("a 422 detail array is flattened into a readable message", async ({ page, api }) => {
    api.reply("POST", "/job/search", 422, {
        detail: [{ loc: ["body", "location"], msg: "String should have at most 120 characters", type: "string_too_long" }],
    });
    await page.goto("/search");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText("location: String should have at most 120 characters")).toBeVisible();
});

test("profile load failure offers a retry", async ({ page, api }) => {
    api.reply("GET", "/profile/getProfile", 500, DOWN);
    await page.goto("/profile");
    await expect(page.getByText("Database unavailable")).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});
