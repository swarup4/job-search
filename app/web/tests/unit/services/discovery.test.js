import { describe, expect, it } from "vitest";

import { getTierSettings, listCareerSources, updateCareerSource } from "@/services/discovery";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("discovery service", () => {
    it("lists career sources on the API server", async () => {
        await listCareerSources();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/career-source" });
    });

    it("patches one source", async () => {
        await updateCareerSource("s1", { enabled: false });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PATCH",
            url: "/career-source/s1",
            body: { enabled: false },
        });
    });

    it("reads tier settings from the AI tier, not the API server", async () => {
        await getTierSettings();
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "GET", url: "/settings" });
        expect(mocks.api.history).toHaveLength(0);
    });
});
