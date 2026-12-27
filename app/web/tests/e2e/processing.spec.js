import { expect, signIn, test } from "./support/test";

const run = { id: "r1", status: "running", mode: "all", jobIds: [], results: [], total: 4, atOnce: 1, startedAt: new Date(Date.now() - 60_000).toISOString() };
const EVENTS = [
    { type: "run_started", run },
    { type: "job_started", jobId: "j1", title: "Data Engineer", company: "Acme" },
    { type: "job_done", jobId: "j1", title: "Data Engineer", company: "Acme", steps: {} },
    { type: "job_started", jobId: "j2", title: "Platform Engineer", company: "Globex" },
];

test("a processing run stays on screen across pages and a refresh", async ({ page, api }) => {
    await signIn(page);
    await page.route("**/api/runs/enrichment/events", async (route) => {
        // Resuming after the last event: nothing new, so the stream stays open.
        if (route.request().headers()["last-event-id"]) return;
        if (route.request().method() === "OPTIONS") return route.fallback();
        const body = EVENTS.map((event, i) => `id: ${i + 1}\ndata: ${JSON.stringify({ ...event, at: new Date().toISOString(), replay: true })}\n\n`).join("");
        await route.fulfill({ status: 200, contentType: "text/event-stream", headers: { "access-control-allow-origin": "*" }, body });
    });

    const main = page.getByRole("main");
    const bar = main.getByText("Processing jobs · 1 of 4");
    await page.goto("/unprocessed");
    await expect(bar).toBeVisible();

    const sidebar = page.getByRole("complementary");
    await sidebar.getByRole("link", { name: /^Applications/ }).click();
    await expect(page).toHaveURL(/applications/);
    await expect(sidebar.getByText("1 of 4")).toBeVisible();
    await expect(sidebar.getByText(/Platform Engineer · Globex/)).toBeVisible();

    await sidebar.getByRole("link", { name: /^Search jobs/ }).click();
    await expect(page).toHaveURL(/search/);
    await expect(bar).toHaveCount(0);
    await expect(sidebar.getByText("1 of 4")).toBeVisible();

    await page.reload();
    await sidebar.getByRole("link", { name: /Process jobs.*1 of 4/ }).click();
    await expect(page).toHaveURL(/unprocessed/);
    await expect(bar).toBeVisible();
    await expect(main.getByRole("button", { name: "Stop after this one" })).toBeVisible();
    expect(api.calls("POST", "/runs/enrichment")).toHaveLength(0);
});
