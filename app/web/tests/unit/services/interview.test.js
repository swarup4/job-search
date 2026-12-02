import { describe, expect, it } from "vitest";

import { buildInterviewPrep, getInterviewPrep } from "@/services/interview";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("interview service", () => {
    it("reads the stored pack from the API server", async () => {
        await getInterviewPrep("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/application/prep/j1" });
    });

    it("builds a pack on the AI tier with a long timeout", async () => {
        await buildInterviewPrep("j1");
        const request = onlyRequest(mocks.ai);
        expect(request).toMatchObject({ method: "POST", url: "/interview/j1" });
        expect(request.timeout).toBe(120000);
    });
});
