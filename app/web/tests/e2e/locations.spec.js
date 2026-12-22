import { expect, signIn, test } from "./support/test";

import { fixture } from "./support/mockApi";

test("a picked country's + chips land in Selected locations", async ({ page, api }) => {
    await signIn(page);
    const preferences = { ...fixture("settings").preferences, locations: ["Springfield"] };
    api.override("GET", "/preference", () => ({ status: 200, body: preferences }));
    await page.goto("/settings");

    const search = page.getByRole("combobox", { name: "Locations" });
    await search.fill("india");
    await search.press("Enter");
    await expect(search).toHaveValue("");
    await page.getByRole("button", { name: "Add Bengaluru" }).click();
    await page.getByRole("button", { name: "Add Hyderabad" }).click();
    await expect(page.getByRole("button", { name: "Add Bengaluru" })).toHaveCount(0);

    const selected = page.getByRole("list", { name: "Selected locations" });
    await expect(selected.getByRole("listitem")).toHaveText(["Springfield · all cities", "Bengaluru, IN", "Hyderabad, IN"]);

    await selected.getByRole("button", { name: "Remove Hyderabad, IN" }).click();
    await expect(selected.getByRole("listitem")).toHaveCount(2);
    await expect(page.getByRole("button", { name: "Add Hyderabad" })).toBeVisible();

    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Search targets saved. The next discovery run uses them.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Saved", exact: true })).toHaveClass(/btn-gloss--success/);
    expect(api.calls("PUT", "/preference").at(-1).body.locations).toEqual(["Springfield", "Bengaluru, IN"]);
});
