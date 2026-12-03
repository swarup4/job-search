import { expect, fixture, signIn, test } from "./support/test";

test.beforeEach(async ({ page }) => {
    await signIn(page);
});

test("the keyword gate starts empty and sends exactly what was checked", async ({ page, api }) => {
    api.reply("GET", "/job/getJobDetails/:id", 200, { ...fixture("jobDetails"), match: fixture("match") });
    await page.goto("/jobs/job-1?from=search");
    await expect(page.getByRole("heading", { level: 1, name: "Backend Engineer" })).toBeVisible();

    await page.getByRole("link", { name: "Review 3 missing keywords" }).click();
    await expect(page).toHaveURL("/jobs/job-1/keywords?from=search");
    await expect(page.getByRole("heading", { name: "Choose what goes into your resume" })).toBeVisible();

    const boxes = page.getByRole("checkbox");
    await expect(boxes).toHaveCount(3);
    for (const box of await boxes.all()) await expect(box).toHaveAttribute("aria-checked", "false");
    await expect(page.getByText("Nothing selected yet")).toBeVisible();
    await expect(page.getByRole("button", { name: "Tailor resume" })).toBeDisabled();
    await expect(page.getByRole("button", { name: /select all|approve all|accept all/i })).toHaveCount(0);
    await expect(page.getByText(/select all|approve all/i)).toHaveCount(0);

    await page.getByRole("button", { name: /Kubernetes/ }).click();
    await page.getByRole("button", { name: /GraphQL/ }).click();
    await expect(page.getByRole("button", { name: /Terraform/ }).getByRole("checkbox")).toHaveAttribute("aria-checked", "false");

    await page.getByRole("button", { name: "Tailor with 2 selected" }).click();
    await expect(page).toHaveURL("/jobs/job-1/preview?from=search");

    const calls = api.calls("POST", "/match/selection/:id");
    expect(calls).toHaveLength(1);
    expect(calls[0].path).toBe("/match/selection/job-1");
    expect(calls[0].body.skip).toBe(false);
    expect(Object.keys(calls[0].body).sort()).toEqual(["selectedKeys", "skip"]);
    expect([...calls[0].body.selectedKeys].sort()).toEqual(["graphql", "kubernetes"]);
});

test("choosing again after an answer starts from nothing checked", async ({ page, api }) => {
    api.reply("GET", "/match/getMatch/:id", 200, {
        ...fixture("match"),
        review: { state: "selected", selectedKeys: ["kubernetes", "terraform"] },
    });
    await page.goto("/jobs/job-1/keywords");
    await expect(page.getByText("You chose 2 keywords")).toBeVisible();

    await page.getByRole("button", { name: "Choose again" }).click();
    const boxes = page.getByRole("checkbox");
    await expect(boxes).toHaveCount(3);
    for (const box of await boxes.all()) await expect(box).toHaveAttribute("aria-checked", "false");
});
