import { describe, expect, it } from "vitest";

import { buildInterviewPrep, completeInterviewPrep, getInterviewPrep } from "@/services/interview";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("interview service", () => {
    it("reads the stored pack from the API server", async () => {
        await getInterviewPrep("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/application/prep/j1" });
    });

    it("deletes the pack when the prep is complete", async () => {
        await completeInterviewPrep("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "DELETE", url: "/application/prep/j1" });
    });

    it("builds one round on the AI tier with a long timeout", async () => {
        await buildInterviewPrep("j1", "technical");
        const request = onlyRequest(mocks.ai);
        expect(request).toMatchObject({ method: "POST", url: "/interview/j1", params: { round: "technical" } });
        expect(request.timeout).toBe(900000);
    });
});
