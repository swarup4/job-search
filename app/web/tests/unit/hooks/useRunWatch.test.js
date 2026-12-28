import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RETRY_DELAYS_MS } from "@/hooks/useRun";
import { useRunWatch } from "@/hooks/useRunWatch";
import { ApiError, followRun } from "@/services";

vi.mock("@/services", async (importOriginal) => ({ ...(await importOriginal()), followRun: vi.fn() }));

const STARTED = {
    type: "run_started",
    run: { id: "r1", status: "running", companies: 94, startedAt: "2026-01-01T00:00:00Z" },
};
const COMPANY = { type: "company_done", name: "Acme" };
const FAILED = { type: "run_done", status: "failed", finishedAt: "2026-01-01T00:05:00Z" };
const plays =
    (...events) =>
    async (_kind, { onEvent }) => {
        events.forEach((event) => onEvent(event));
    };
const wait = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));

describe("useRunWatch", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        followRun.mockReset();
    });
    afterEach(() => vi.useRealTimers());

    it("reconnects after a drop and hears how the run ended", async () => {
        followRun.mockImplementationOnce(plays(STARTED, COMPANY)).mockImplementationOnce(plays(STARTED, COMPANY, FAILED));
        const { result } = renderHook(() => useRunWatch("discovery"));
        await wait(0);
        expect(result.current).toMatchObject({ status: "running", done: 1, total: 94 });
        await wait(RETRY_DELAYS_MS[0]);
        expect(result.current).toMatchObject({ status: "failed", done: 1 });
        await wait(60_000);
        expect(followRun).toHaveBeenCalledTimes(2);
    });

    it("shows no run once it is gone", async () => {
        followRun.mockImplementationOnce(plays(STARTED)).mockResolvedValue({ none: true });
        const { result } = renderHook(() => useRunWatch("discovery"));
        await wait(RETRY_DELAYS_MS[0]);
        expect(result.current).toBeNull();
        expect(followRun).toHaveBeenCalledTimes(2);
    });

    it("stops the clock when the AI tier cannot be reached", async () => {
        followRun.mockImplementationOnce(plays(STARTED)).mockRejectedValue(new ApiError("down"));
        const { result } = renderHook(() => useRunWatch("discovery"));
        await wait(0);
        expect(result.current.status).toBe("running");
        await wait(RETRY_DELAYS_MS.reduce((sum, ms) => sum + ms, 0));
        expect(result.current).toBeNull();
    });
});
