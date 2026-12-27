import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { RETRY_DELAYS_MS, useRun } from "@/hooks/useRun";
import { ApiError, followRun, startRun } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followRun: vi.fn(),
    startRun: vi.fn(),
}));

const RETRYING_MS = RETRY_DELAYS_MS.reduce((sum, ms) => sum + ms, 0) + 1000;

const started = { id: "r1", status: "running", results: [], total: 0, scored: 0, failed: 0, jobIds: [] };

/** followRun that plays `events` (with ids from 1) and then resolves with `outcome`. */
function streaming(events, outcome) {
    followRun.mockImplementation(async (_kind, { onEvent }) => {
        events.forEach((event, i) => onEvent(event, i + 1));
        return outcome;
    });
}

describe("useRun", () => {
    it("starts idle", () => {
        const { result } = renderHook(() => useRun("scoring"));
        expect(result.current).toMatchObject({ run: null, running: false, error: null, watching: true });
    });

    it("starts a run, follows it, and finishes", async () => {
        startRun.mockResolvedValue(started);
        const done = { type: "run_done", status: "done", error: null, finishedAt: "2026-01-01T00:00:00Z" };
        streaming([
            { type: "run_started", run: started },
            { type: "progress", total: 2 },
            { type: "job_done", jobId: "j1", scored: 1, failed: 0 },
            { type: "company_done", name: "Example Corp" },
            done,
        ]);
        const onEvent = vi.fn();
        const onFinished = vi.fn();
        const { result } = renderHook(() => useRun("scoring", { onEvent, onFinished }));

        let outcome;
        await act(async () => {
            outcome = await result.current.start({ jobIds: ["j1"] });
        });

        expect(outcome).toEqual({ run: started });
        expect(startRun).toHaveBeenCalledWith("scoring", { jobIds: ["j1"] });
        expect(followRun).toHaveBeenCalledWith("scoring", expect.objectContaining({ lastEventId: null }));
        await waitFor(() => expect(result.current.run.status).toBe("done"));
        expect(result.current.run).toMatchObject({
            total: 2,
            scored: 1,
            failed: 0,
            finishedAt: done.finishedAt,
            results: [
                { type: "job_done", jobId: "j1", scored: 1, failed: 0 },
                { type: "company_done", name: "Example Corp" },
            ],
        });
        expect(result.current.running).toBe(false);
        expect(result.current.error).toBeNull();
        expect(onEvent).toHaveBeenCalledTimes(5);
        expect(onEvent).toHaveBeenCalledWith(done, { replay: false });
        expect(onFinished).toHaveBeenCalledWith(done);
    });

    it("joining a run already going hides replayed events from onFinished", async () => {
        startRun.mockResolvedValue({ ...started, results: [{ type: "job_done" }] });
        const done = { type: "run_done", status: "done", replay: true };
        streaming([{ type: "run_started", run: started, replay: true }, done]);
        const onEvent = vi.fn();
        const onFinished = vi.fn();
        const { result } = renderHook(() => useRun("scoring", { onEvent, onFinished }));

        await act(() => result.current.start());
        await waitFor(() => expect(onEvent).toHaveBeenCalledWith(done, { replay: true }));
        expect(onFinished).not.toHaveBeenCalled();
    });

    it("a run this page started announces events even if marked replay", async () => {
        startRun.mockResolvedValue(started);
        const done = { type: "run_done", status: "done", replay: true };
        streaming([done]);
        const onFinished = vi.fn();
        const { result } = renderHook(() => useRun("scoring", { onFinished }));
        await act(() => result.current.start());
        await waitFor(() => expect(onFinished).toHaveBeenCalledWith(done));
    });

    it("reports a start the API refused", async () => {
        startRun.mockRejectedValue(new ApiError("A run is already going.", { status: 409 }));
        const { result } = renderHook(() => useRun("discovery"));
        let outcome;
        await act(async () => {
            outcome = await result.current.start();
        });
        expect(outcome).toEqual({ error: "A run is already going." });
        expect(result.current.error).toBe("A run is already going.");
        expect(followRun).not.toHaveBeenCalled();
    });

    it("uses a generic message for an unexpected start failure", async () => {
        startRun.mockRejectedValue(new Error("boom"));
        const { result } = renderHook(() => useRun("discovery"));
        await act(() => result.current.start());
        expect(result.current.error).toBe("Could not start the run.");
    });

    it("says the run has ended when it is gone, and stops showing it as running", async () => {
        startRun.mockResolvedValue(started);
        streaming([], { none: true });
        const { result } = renderHook(() => useRun("scoring"));
        await act(() => result.current.start());
        await waitFor(() => expect(result.current.error).toMatch(/This run has ended/));
        expect(result.current.running).toBe(false);
    });

    it("reconnects after the last event when the stream closes mid-run", async () => {
        vi.useFakeTimers();
        try {
            startRun.mockResolvedValue(started);
            followRun.mockImplementationOnce(async (_kind, { onEvent }) => {
                onEvent({ type: "progress", total: 3 }, 7);
            });
            const { result } = renderHook(() => useRun("scoring"));
            await act(() => result.current.start());

            streaming([{ type: "run_done", status: "done" }]);
            await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAYS_MS[0]));
            expect(followRun).toHaveBeenLastCalledWith("scoring", expect.objectContaining({ lastEventId: 7 }));
            expect(result.current.run.status).toBe("done");
            expect(result.current.error).toBeNull();
        } finally {
            vi.useRealTimers();
        }
    });

    it("says progress was lost when every reconnect closes before run_done", async () => {
        vi.useFakeTimers();
        try {
            startRun.mockResolvedValue(started);
            streaming([]);
            const { result } = renderHook(() => useRun("scoring"));
            await act(() => result.current.start());
            expect(result.current.error).toBeNull();

            await act(() => vi.advanceTimersByTimeAsync(RETRYING_MS));
            expect(followRun).toHaveBeenCalledTimes(RETRY_DELAYS_MS.length + 1);
            expect(result.current.error).toBe("Lost the run's progress.");
            expect(result.current.watching).toBe(false);
            expect(result.current.running).toBe(true);
        } finally {
            vi.useRealTimers();
        }
    });

    it("shows a stream failure and resumes after the last event on checkAgain", async () => {
        vi.useFakeTimers();
        startRun.mockResolvedValue(started);
        followRun.mockImplementationOnce(async (_kind, { onEvent }) => {
            onEvent({ type: "progress", total: 3 }, 41);
            throw new ApiError("AI tier went away", { status: null });
        });
        followRun.mockRejectedValue(new ApiError("AI tier went away", { status: null }));
        const { result } = renderHook(() => useRun("scoring"));
        await act(() => result.current.start());
        await act(() => vi.advanceTimersByTimeAsync(RETRYING_MS));
        vi.useRealTimers();
        expect(result.current.error).toBe("AI tier went away");
        expect(result.current.watching).toBe(false);

        streaming([{ type: "run_done", status: "done" }]);
        await act(async () => result.current.checkAgain());
        expect(followRun).toHaveBeenLastCalledWith("scoring", expect.objectContaining({ lastEventId: 41 }));
        await waitFor(() => expect(result.current.run.status).toBe("done"));
        expect(result.current.error).toBeNull();
    });

    it("aborts the stream on unmount", async () => {
        startRun.mockResolvedValue(started);
        let signal;
        followRun.mockImplementation((_kind, options) => {
            signal = options.signal;
            return new Promise(() => {});
        });
        const { result, unmount } = renderHook(() => useRun("scoring"));
        await act(() => result.current.start());
        expect(signal.aborted).toBe(false);
        unmount();
        expect(signal.aborted).toBe(true);
    });

    it("joins quietly: no run is an answer, not an error", async () => {
        followRun.mockResolvedValue({ none: true });
        const { result } = renderHook(() => useRun("enrichment"));
        let outcome;
        await act(async () => {
            outcome = await result.current.join();
        });
        expect(outcome).toBe("none");
        expect(result.current.error).toBeNull();
    });

    it("pauses: closes the stream and keeps the run shown", async () => {
        let signal;
        followRun.mockImplementation((_kind, { onEvent, signal: given }) => {
            signal = given;
            onEvent({ type: "run_started", run: started, replay: true }, 1);
            return new Promise(() => {});
        });
        const { result } = renderHook(() => useRun("enrichment"));
        act(() => void result.current.join());
        act(() => result.current.pause());
        expect(signal.aborted).toBe(true);
        expect(result.current.running).toBe(true);
    });
});
