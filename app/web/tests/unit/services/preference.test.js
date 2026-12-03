import { describe, expect, it } from "vitest";

import { getPreferences, savePreferences } from "@/services/preference";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("preference service", () => {
    it("reads the saved targets", async () => {
        await getPreferences();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/preference" });
    });

    it("replaces the whole form", async () => {
        const preferences = { roles: ["Engineer"], locations: ["Springfield"] };
        await savePreferences(preferences);
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "PUT", url: "/preference", body: preferences });
    });
});
