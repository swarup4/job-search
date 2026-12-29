import { expect, signIn, test } from "./support/test";

test.beforeEach(async ({ page }) => {
    await signIn(page);
});

test("filters are sent and results render", async ({ page, api }) => {
    await page.goto("/search");
    await expect(page.getByText("Search to see jobs")).toBeVisible();

    const keywords = page.getByPlaceholder("e.g. Python — press Enter to add");
    await keywords.fill("python");
    await keywords.press("Enter");
    await page.getByLabel("Company").fill("Acme");
    await page.getByLabel("Location").fill("Springfield");
    await page.getByRole("button", { name: "Search", exact: true }).click();

    await expect(page.getByRole("link", { name: "Backend Engineer" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Data Analyst" })).toBeVisible();
    await expect(page.getByText("jobs match")).toBeVisible();

    const [call] = api.calls("POST", "/job/search");
    expect(call.body).toEqual({ keywords: ["python"], techStack: [], company: "Acme", location: "Springfield", limit: 20, skip: 0 });
    await expect(page).toHaveURL(/keywords=python/);
});

test("your years of experience are sent, and the chip removes them", async ({ page, api }) => {
    await page.goto("/search?company=Acme");
    await page.getByRole("button", { name: "More fields" }).click();
    await page.getByLabel("Your experience (yrs)").fill("0");
    await page.getByRole("button", { name: "Search", exact: true }).click();

    await expect(page).toHaveURL(/experience=0/);
    expect(api.calls("POST", "/job/search").at(-1).body.experience).toBe("0");
    await page.getByRole("button", { name: /years of experience/ }).click();
    await expect(page).not.toHaveURL(/experience/);
});

test("an empty result shows the empty state", async ({ page, api }) => {
    api.reply("POST", "/job/search", 200, { total: 0, indexed: 42, jobs: [] });
    await page.goto("/search");
    await page.getByLabel("Company").fill("Nobody Inc");
    await page.getByRole("button", { name: "Search", exact: true }).click();

    await expect(page.getByText("Nothing matches those fields")).toBeVisible();
    await page.getByRole("button", { name: "Clear all fields" }).click();
    await expect(page.getByText("Search to see jobs")).toBeVisible();
});

test("the bookmark on a result shortlists the job", async ({ page, api }) => {
    await page.goto("/search?company=Acme");
    const bookmark = page.getByRole("button", { name: "Add to shortlist" }).first();
    await bookmark.click();

    await expect(page.getByText("Added to your shortlist.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Remove from shortlist" }).first()).toHaveAttribute("aria-pressed", "true");
    expect(api.calls("POST", "/application/shortlist/:id").map((c) => c.path)).toEqual(["/application/shortlist/job-1"]);
});
