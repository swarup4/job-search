import { describe, expect, it } from "vitest";

import { clearErrorLog, getErrorLog } from "@/services/errorLog";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("errorLog service", () => {
    it("reads the newest 200 by default", async () => {
        await getErrorLog();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/errorLog", params: { limit: 200 } });
    });

    it("takes a limit", async () => {
        await getErrorLog(5);
        expect(onlyRequest(mocks.api).params).toEqual({ limit: 5 });
    });

    it("clears the log", async () => {
        await clearErrorLog();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "DELETE", url: "/errorLog" });
    });
});
