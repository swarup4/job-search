import { describe, expect, it } from "vitest";

import { applyCuts, suggestCuts, tailorResume } from "@/services/tailoring";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("tailoring service", () => {
    it("tailors on the AI tier with a 90s timeout", async () => {
        await tailorResume("j1");
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "POST", url: "/tailoring/j1", timeout: 90000 });
        expect(mocks.api.history).toHaveLength(0);
    });

    it("suggests cuts with a 60s timeout", async () => {
        await suggestCuts("j1");
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "POST", url: "/tailoring/cuts/j1", timeout: 60000 });
    });

    it("applies the chosen cuts", async () => {
        await applyCuts("j1", [12, 14]);
        expect(onlyRequest(mocks.ai)).toMatchObject({
            method: "POST",
            url: "/tailoring/cut/j1",
            body: { lines: [12, 14] },
        });
    });
});
