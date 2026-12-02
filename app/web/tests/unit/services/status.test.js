import { describe, expect, it } from "vitest";

import { getStatus } from "@/services/status";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi({ badges: { pending: 1 } });

describe("status service", () => {
    it("reads the status", async () => {
        await expect(getStatus()).resolves.toEqual({ badges: { pending: 1 } });
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/status" });
    });

    it.each([
        ["a 500", (m) => m.onGet("/status").reply(500)],
        ["an unreachable API", (m) => m.onGet("/status").networkError()],
    ])("answers null on %s instead of throwing", async (_, fail) => {
        mocks.api.reset();
        fail(mocks.api);
        await expect(getStatus()).resolves.toBeNull();
    });
});
