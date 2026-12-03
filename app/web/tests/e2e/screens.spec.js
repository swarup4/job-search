import { expect, signIn, test } from "./support/test";

test.beforeEach(async ({ page }) => {
    await signIn(page);
});

test("shortlist lists saved jobs and removes one", async ({ page, api }) => {
    await page.goto("/shortlist");
    await expect(page.getByRole("link", { name: "Platform Engineer" })).toBeVisible();
    await expect(page.getByRole("link", { name: "QA Engineer" })).toBeVisible();
    await expect(page.getByText("2 saved jobs")).toBeVisible();

    await page.getByRole("button", { name: "Remove from shortlist" }).first().click();
    await expect(page.getByRole("link", { name: "Platform Engineer" })).toHaveCount(0);
    expect(api.calls("DELETE", "/application/shortlist/:id").map((c) => c.path)).toEqual([
        "/application/shortlist/job-3",
    ]);
});

test("applications shows shortlisted, staged and submitted sections", async ({ page, api }) => {
    await page.goto("/applications");
    await expect(page.getByText("Shortlisted — being prepared")).toBeVisible();
    await expect(page.getByText("Staged — you submit this yourself")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Submitted" })).toBeVisible();

    await expect(page.getByRole("link", { name: "Platform Engineer" })).toBeVisible();
    await expect(page.getByRole("link", { name: "ML Engineer" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Frontend Developer" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Open & autofill" })).toHaveAttribute("href", "https://jobs.example.com/apply/4");
});

test("profile save sends only the changed fields", async ({ page, api }) => {
    await page.goto("/profile");
    const name = page.getByLabel("Full name");
    await expect(name).toHaveValue("Test User");
    await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();

    await name.fill("Test User Renamed");
    await page.getByLabel(/^Phone/).fill("+1 555 0100 999");
    // The store catches up on a 2s debounce; Save enables once it has.
    await expect(page.getByRole("button", { name: "Save changes" })).toBeEnabled({ timeout: 5000 });
    await page.getByRole("button", { name: "Save changes" }).click();

    await expect(page.getByText("Personal details saved.")).toBeVisible();
    expect(api.calls("PATCH", "/account/updateAccount").map((c) => c.body)).toEqual([{ name: "Test User Renamed" }]);
    expect(api.calls("PATCH", "/profile/updateProfile").map((c) => c.body)).toEqual([{ phone: "+1 555 0100 999" }]);
    await expect(page.locator("aside").getByText("Test User Renamed")).toBeVisible();
});

test("profile shows a validation message and does not save", async ({ page, api }) => {
    await page.goto("/profile");
    const phone = page.getByLabel(/^Phone/);
    await phone.fill("12");
    await phone.blur();
    await expect(page.getByText("Enter a valid phone number.")).toBeVisible();
    const save = page.getByRole("button", { name: "Save changes" });
    await expect(save).toBeEnabled({ timeout: 5000 });
    await save.click();
    await expect(page.getByText("Enter a valid phone number.")).toBeVisible();
    await expect(page.getByText("Personal details saved.")).toHaveCount(0);
    expect(api.calls("PATCH", "/profile/updateProfile")).toHaveLength(0);
    expect(api.calls("PATCH", "/account/updateAccount")).toHaveLength(0);
});

test("settings renders and API tokens can be created and revoked", async ({ page, api }) => {
    await page.goto("/settings");
    await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Search targets" })).toBeVisible();
    await expect(page.getByText("test-model:7b", { exact: true })).toBeVisible();
    await expect(page.getByText("laptop", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: "New token" }).click();
    const dialog = page.getByRole("dialog", { name: "New API token" });
    await dialog.getByLabel("Name").fill("ci runner");
    await dialog.getByRole("button", { name: "Create token" }).click();

    const created = page.getByRole("dialog", { name: "Copy your token now" });
    await expect(created.getByRole("textbox")).toHaveValue("jp_pat_FAKE0123456789");
    expect(api.calls("POST", "/account/token").map((c) => c.body)).toEqual([{ name: "ci runner" }]);
    await created.getByRole("button", { name: "Done" }).click();
    await expect(page.getByText("ci runner")).toBeVisible();

    const row = page
        .locator("div")
        .filter({ has: page.getByText("laptop", { exact: true }) })
        .filter({ has: page.getByRole("button", { name: "Revoke" }) })
        .last();
    await row.getByRole("button", { name: "Revoke" }).click();
    await expect(row.getByRole("button", { name: "Cancel" })).toBeVisible();
    expect(api.calls("DELETE", "/account/token/:id")).toHaveLength(0);
    await row.getByRole("button", { name: "Revoke" }).click();
    await expect(page.getByText("Revoked “laptop”.")).toBeVisible();
    await expect(page.getByText("laptop", { exact: true })).toHaveCount(0);
    expect(api.calls("DELETE", "/account/token/:id").map((c) => c.path)).toEqual(["/account/token/tok-1"]);
});
