import { describe, expect, it } from "vitest";

import { getIndexStats, reindexProfile } from "@/services/retrieval";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("retrieval service", () => {
    it("reads index stats", async () => {
        await getIndexStats();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/resume-chunk/stats" });
    });

    it("re-cuts the profile", async () => {
        await reindexProfile();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "POST", url: "/profile/reindex" });
    });
});
