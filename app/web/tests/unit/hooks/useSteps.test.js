import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { activityOf, msOf, useActiveSteps, useJobSteps } from "@/hooks/useSteps";
import { RETRY_DELAYS_MS } from "@/hooks/useRun";
import { followActiveSteps, getActiveSteps, getJobSteps } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followActiveSteps: vi.fn(),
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

/** Stands in for the server's stream: each call opens a connection the test pushes on or drops. */
function mockStream() {
    const connections = [];
    followActiveSteps.mockImplementation(
        ({ onSteps, signal }) =>
            new Promise((resolve, reject) => {
                connections.push({ push: onSteps, drop: resolve, fail: reject, signal });
                signal.addEventListener("abort", () => resolve());
            })
    );
    return connections;
}

function setHidden(hidden) {
    vi.spyOn(document, "hidden", "get").mockReturnValue(hidden);
    document.dispatchEvent(new Event("visibilitychange"));
}

const ROW = { jobId: "j1", step: "match", state: "running", title: "Engineer" };

describe("useJobSteps", () => {
    it("reads once on open and once per push, never on a timer", async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        const connections = mockStream();
        getJobSteps.mockResolvedValueOnce(steps(RUNNING)).mockResolvedValue(steps(DONE));

        const { result } = renderHook(() => useJobSteps("j1"));
        await waitFor(() => expect(result.current.steps?.process.state).toBe("running"));
        await act(() => vi.advanceTimersByTimeAsync(120_000));
        expect(getJobSteps).toHaveBeenCalledTimes(1);

        await act(async () => connections[0].push([]));
        expect(result.current.steps.process.state).toBe("done");
        expect(getJobSteps).toHaveBeenCalledTimes(2);
    });

    it("keeps the last answer when a read fails", async () => {
        const connections = mockStream();
        getJobSteps.mockResolvedValueOnce(steps(RUNNING)).mockRejectedValue(new Error("offline"));
        const { result } = renderHook(() => useJobSteps("j1"));
        await waitFor(() => expect(result.current.steps?.process.state).toBe("running"));
        await act(async () => connections[0].push([]));
        expect(result.current.steps.process.state).toBe("running");
    });
});

describe("useActiveSteps", () => {
    it("shares one connection, closed when the last subscriber leaves", async () => {
        const connections = mockStream();
        const first = renderHook(() => useActiveSteps());
        const second = renderHook(() => useActiveSteps());
        expect(first.result.current).toBeNull();
        act(() => connections[0].push([ROW]));
        expect(first.result.current).toEqual([ROW]);
        expect(second.result.current).toEqual([ROW]);
        expect(connections).toHaveLength(1);

        first.unmount();
        expect(connections[0].signal.aborted).toBe(false);
        second.unmount();
        expect(connections[0].signal.aborted).toBe(true);
    });

    it("reconnects after a drop, keeping the last list", async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        const connections = mockStream();
        const { result } = renderHook(() => useActiveSteps());
        act(() => connections[0].push([ROW]));

        await act(async () => connections[0].fail(new Error("offline")));
        expect(result.current).toEqual([ROW]);
        await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAYS_MS[0]));
        expect(connections).toHaveLength(2);
        act(() => connections[1].push([]));
        expect(result.current).toEqual([]);
    });

    it("renews the session through a plain read when the stream answers 401", async () => {
        const connections = mockStream();
        getActiveSteps.mockResolvedValue([]);
        renderHook(() => useActiveSteps());
        await act(async () => connections[0].fail(Object.assign(new Error("expired"), { status: 401 })));
        expect(getActiveSteps).toHaveBeenCalledTimes(1);
    });

    it("closes while the tab is hidden and opens again when it shows", async () => {
        const connections = mockStream();
        renderHook(() => useActiveSteps());
        act(() => setHidden(true));
        expect(connections[0].signal.aborted).toBe(true);
        act(() => setHidden(false));
        expect(connections).toHaveLength(2);
        expect(connections[1].signal.aborted).toBe(false);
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
