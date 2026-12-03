import { describe, expect, it } from "vitest";

import { getMatch, recordSelection, skipSelection } from "@/services/match";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("match service", () => {
    it("getMatch reads the match", async () => {
        await getMatch("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/match/getMatch/j1" });
    });

    it("getMatch is null before the job is scored", async () => {
        mocks.api.reset();
        mocks.api.onGet("/match/getMatch/j1").reply(404);
        await expect(getMatch("j1")).resolves.toBeNull();
    });

    it("recordSelection sends exactly the keys given, never skipping", async () => {
        await recordSelection("j1", ["graphql", "kubernetes"]);
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "POST",
            url: "/match/selection/j1",
            body: { selectedKeys: ["graphql", "kubernetes"], skip: false },
        });
    });

    it("recordSelection with nothing chosen is still an answer, not a skip", async () => {
        await recordSelection("j1", []);
        expect(onlyRequest(mocks.api).body).toEqual({ selectedKeys: [], skip: false });
    });

    it("skipSelection selects nothing", async () => {
        await skipSelection("j1");
        expect(onlyRequest(mocks.api).body).toEqual({ selectedKeys: [], skip: true });
    });
});
