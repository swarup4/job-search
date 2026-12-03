import { describe, expect, it } from "vitest";

import { getInsights, getSkillGaps } from "@/services/insights";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("insights service", () => {
    it("reads the insights", async () => {
        await getInsights();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/application/insights" });
    });

    it("reads skill gaps, 20 by default", async () => {
        await getSkillGaps();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/match/skillGaps", params: { limit: 20 } });
        mocks.api.resetHistory();
        await getSkillGaps(3);
        expect(onlyRequest(mocks.api).params).toEqual({ limit: 3 });
    });
});
