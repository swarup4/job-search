import { describe, expect, it } from "vitest";

import { createApiToken, listApiTokens, revokeApiToken } from "@/services/apiToken";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("apiToken service", () => {
    it.each([
        ["listApiTokens", () => listApiTokens(), { method: "GET", url: "/account/token" }],
        ["createApiToken", () => createApiToken("laptop"), { method: "POST", url: "/account/token", body: { name: "laptop" } }],
        ["revokeApiToken", () => revokeApiToken("t1"), { method: "DELETE", url: "/account/token/t1" }],
    ])("%s", async (_, call, expected) => {
        await call();
        expect(onlyRequest(mocks.api)).toMatchObject(expected);
    });
});
