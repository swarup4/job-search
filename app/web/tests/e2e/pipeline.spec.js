import { expect, fixture, signIn, test } from "./support/test";

test.beforeEach(async ({ page }) => {
    await signIn(page);
});

test("cards render under their column", async ({ page, api }) => {
    await page.goto("/");
    const columns = {
        New: ["Backend Engineer", "Data Analyst"],
        Reviewed: ["Platform Engineer"],
        Tailored: ["ML Engineer"],
        Applied: ["Frontend Developer"],
        Interview: ["Staff Engineer"],
    };
    for (const [label, titles] of Object.entries(columns)) {
        const column = page.locator("section").filter({ has: page.getByRole("heading", { level: 2, name: label, exact: true }) });
        await expect(column.getByRole("heading", { level: 3 })).toHaveText(titles);
    }
    await expect(page.getByText("job-4_v1.tex")).toBeVisible();
});

test("the review banner shows pending work and links to the keyword gate", async ({ page, api }) => {
    await page.goto("/");
    await expect(page.getByText("Pending your review")).toBeVisible();
    await expect(page.getByText(/2 keyword selections · 1 application to submit/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Select keywords" })).toHaveAttribute(
        "href",
        "/jobs/job-1/keywords?from=board"
    );
});

test("the review banner is hidden when nothing waits", async ({ page, api }) => {
    const status = fixture("status");
    api.reply("GET", "/status", 200, {
        ...status,
        badges: { ...status.badges, keywordSelections: 0, staged: 0, nextJobId: null },
    });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 2, name: "New", exact: true })).toBeVisible();
    await expect(page.getByText("Pending your review")).toHaveCount(0);
});
