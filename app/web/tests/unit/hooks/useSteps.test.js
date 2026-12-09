import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FAST_MS, activityOf, msOf, useActiveSteps, useJobSteps } from "@/hooks/useSteps";
import { announceSteps } from "@/lib/progress";
import { getActiveSteps, getJobSteps } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    getActiveSteps: vi.fn(),
    getJobSteps: vi.fn(),
}));

const WAITING = { state: "waiting", startedAt: null, finishedAt: null, error: null };
const steps = (process) => ({ process, match: WAITING, tailor: WAITING, interviewPrep: WAITING });
const RUNNING = { ...WAITING, state: "running", startedAt: "2026-12-07T04:00:00Z" };
const DONE = { ...RUNNING, state: "done", finishedAt: "2026-12-07T04:01:30Z" };

afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
});

describe("useJobSteps", () => {
    it("polls while a step runs, then stops once it ends", async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        getJobSteps.mockResolvedValueOnce(steps(RUNNING)).mockResolvedValue(steps(DONE));

        const { result } = renderHook(() => useJobSteps("j1"));
        await waitFor(() => expect(result.current.steps?.process.state).toBe("running"));

        await act(() => vi.advanceTimersByTimeAsync(FAST_MS));
        expect(result.current.steps.process.state).toBe("done");

        const calls = getJobSteps.mock.calls.length;
        await act(() => vi.advanceTimersByTimeAsync(FAST_MS * 5));
        expect(getJobSteps).toHaveBeenCalledTimes(calls);
    });

    it("reads again when a step is announced", async () => {
        getJobSteps.mockResolvedValueOnce(steps(WAITING)).mockResolvedValue(steps(RUNNING));
        const { result } = renderHook(() => useJobSteps("j1"));
        await waitFor(() => expect(result.current.steps?.process.state).toBe("waiting"));

        act(() => announceSteps());
        await waitFor(() => expect(result.current.steps.process.state).toBe("running"));
    });
});

describe("useActiveSteps", () => {
    it("answers your running steps", async () => {
        getActiveSteps.mockResolvedValue([{ jobId: "j1", step: "match", state: "running", title: "Engineer" }]);
        const { result } = renderHook(() => useActiveSteps());
        await waitFor(() => expect(result.current).toHaveLength(1));
    });

    it("keeps the last answer when a read fails", async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        getActiveSteps
            .mockResolvedValueOnce([{ jobId: "j1", step: "process", state: "running" }])
            .mockRejectedValue(new Error("offline"));
        const { result } = renderHook(() => useActiveSteps());
        await waitFor(() => expect(result.current).toHaveLength(1));
        await act(() => vi.advanceTimersByTimeAsync(FAST_MS));
        expect(result.current).toHaveLength(1);
    });
});

describe("activityOf", () => {
    it("times a running step from its record", () => {
        const activity = activityOf(RUNNING, { kind: "tailor", label: "Resume tailor", fallbackMs: 90_000 });
        expect(activity.status).toBe("running");
        expect(activity.startedAt).toBe(msOf(RUNNING.startedAt));
        expect(activity.expectedMs).toBe(90_000);
    });

    it("has nothing for a step that never ran", () => {
        expect(activityOf(WAITING, { kind: "tailor", fallbackMs: 1 })).toBeNull();
    });

    it("reads server times as UTC", () => {
        expect(msOf("2026-12-07T04:00:00Z")).toBe(Date.UTC(2026, 11, 7, 4));
        expect(msOf(null)).toBeNull();
    });
});
