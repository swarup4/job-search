import { SESSION_KEY, expect, signIn, test } from "./support/test";

test.describe("authentication", () => {
    test("signup creates the account and lands on the Pipeline", async ({ page, api }) => {
        await page.goto("/signup");
        await page.getByLabel("Name").fill("Test User");
        await page.getByLabel("Email").fill("test@example.com");
        await page.getByLabel("Password", { exact: true }).fill("password123");
        await page.getByLabel("Confirm password").fill("password123");
        await page.getByRole("button", { name: "Create account" }).click();

        await expect(page.getByRole("heading", { level: 1, name: "Pipeline" })).toBeVisible();
        expect(api.calls("POST", "/account/signup")[0].body).toEqual({
            name: "Test User",
            email: "test@example.com",
            password: "password123",
        });
    });

    test("signup shows validation messages", async ({ page, api }) => {
        await page.goto("/signup");
        await page.getByRole("button", { name: "Create account" }).click();
        await expect(page.getByText("Enter your name.")).toBeVisible();
        await expect(page.getByText("Enter a password.")).toBeVisible();
        // Once an error shows, it joins the label's text, so the field is found by placeholder.
        await page.getByPlaceholder("At least 8 characters").fill("short");
        await page.getByLabel("Confirm password").fill("different");
        await page.getByLabel("Confirm password").blur();
        await expect(page.getByText("Use at least 8 characters for your password.")).toBeVisible();
        await expect(page.getByText("The two passwords do not match.")).toBeVisible();
        expect(api.calls("POST", "/account/signup")).toHaveLength(0);
    });

    test("login with valid credentials lands on the Pipeline", async ({ page, api }) => {
        await page.goto("/login");
        await page.getByLabel("Email").fill("test@example.com");
        await page.getByLabel("Password", { exact: true }).fill("password123");
        await page.getByRole("button", { name: "Sign in" }).click();

        await expect(page).toHaveURL("/");
        await expect(page.getByRole("heading", { level: 1, name: "Pipeline" })).toBeVisible();
        expect(api.calls("POST", "/account/login")[0].body).toEqual({
            email: "test@example.com",
            password: "password123",
        });
        const stored = await page.evaluate((key) => JSON.parse(sessionStorage.getItem(key)), SESSION_KEY);
        expect(stored.user.email).toBe("test@example.com");
    });

    test("login with invalid credentials shows the server's message", async ({ page, api }) => {
        api.reply("POST", "/account/login", 401, { detail: "Invalid email or password." });
        await page.goto("/login");
        await page.getByLabel("Email").fill("test@example.com");
        await page.getByLabel("Password", { exact: true }).fill("wrong-password");
        await page.getByRole("button", { name: "Sign in" }).click();

        await expect(page.getByText("Invalid email or password.")).toBeVisible();
        await expect(page).toHaveURL(/\/login/);
    });

    test("login shows validation messages on an empty submit", async ({ page, api }) => {
        await page.goto("/login");
        await page.getByRole("button", { name: "Sign in" }).click();
        await expect(page.getByText("Enter your email address.")).toBeVisible();
        await expect(page.getByText("Enter your password.")).toBeVisible();
        await page.getByLabel("Email").fill("not-an-email");
        await page.getByLabel("Email").blur();
        await expect(page.getByText("That does not look like an email address.")).toBeVisible();
        expect(api.calls("POST", "/account/login")).toHaveLength(0);
    });

    test("sign out clears the session and returns to login", async ({ page, api }) => {
        await signIn(page);
        await page.goto("/");
        await expect(page.getByRole("heading", { level: 1, name: "Pipeline" })).toBeVisible();

        await page.getByRole("button", { name: "Sign out" }).click();
        await expect(page).toHaveURL(/\/login/);
        await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
        expect(await page.evaluate((key) => sessionStorage.getItem(key), SESSION_KEY)).toBeNull();
    });

    test("an unauthenticated visit redirects to login", async ({ page, api }) => {
        await page.goto("/applications");
        await expect(page).toHaveURL(/\/login/);
        await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
        expect(api.requests).toHaveLength(0);
    });
});
