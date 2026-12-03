import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MATCH_SCORED, useScoringRun } from "@/hooks/useScoringRun";
import { useRun } from "@/hooks/useRun";
import { toast } from "@/component/ui/toast";

vi.mock("@/hooks/useRun", () => ({ useRun: vi.fn() }));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

let handlers;
let scoring;

beforeEach(() => {
    scoring = { running: false, run: null, start: vi.fn() };
    useRun.mockImplementation((kind, options) => {
        handlers = options;
        return scoring;
    });
});

describe("useScoringRun", () => {
    it("follows the scoring run", () => {
        renderHook(() => useScoringRun());
        expect(useRun).toHaveBeenCalledWith("scoring", expect.any(Object));
    });

    it("starts a run and says it is scoring", async () => {
        scoring.start.mockResolvedValue({ run: { scored: 0, failed: 0 } });
        const { result } = renderHook(() => useScoringRun());
        await act(() => result.current.trigger());
        expect(toast.info).toHaveBeenCalledWith("Scoring your unscored jobs against your resume…");
    });

    it("says how far a joined run has got", async () => {
        scoring.start.mockResolvedValue({ run: { scored: 3, failed: 1 } });
        const { result } = renderHook(() => useScoringRun());
        await act(() => result.current.trigger());
        expect(toast.info).toHaveBeenCalledWith("Scoring in progress — 3 scored so far.");
    });

    it("does not start a second run while one is going", async () => {
        scoring.running = true;
        scoring.run = { scored: 5 };
        const { result } = renderHook(() => useScoringRun());
        await act(() => result.current.trigger());
        expect(scoring.start).not.toHaveBeenCalled();
        expect(toast.info).toHaveBeenCalledWith("Scoring in progress — 5 scored so far.");
    });

    it("shows why a run could not start", async () => {
        scoring.start.mockResolvedValue({ error: "AI tier offline" });
        const { result } = renderHook(() => useScoringRun());
        await act(() => result.current.trigger());
        expect(toast.error).toHaveBeenCalledWith("AI tier offline");
    });

    it("tells job pages a match landed, and toasts it unless replayed", () => {
        renderHook(() => useScoringRun());
        const listener = vi.fn();
        window.addEventListener(MATCH_SCORED, listener);

        handlers.onEvent({ type: "job_done", jobId: "j1", title: "Engineer", score: 81, scored: 2 }, { replay: false });
        expect(listener.mock.calls[0][0].detail).toEqual({ jobId: "j1" });
        expect(toast.success).toHaveBeenCalledWith("Engineer: 81% match (2 scored).");

        handlers.onEvent({ type: "job_done", jobId: "j2", title: "Other" }, { replay: true });
        expect(listener).toHaveBeenCalledTimes(2);
        expect(toast.success).toHaveBeenCalledTimes(1);

        handlers.onEvent({ type: "job_done", jobId: "j3", title: "", error: "Model timeout" }, { replay: false });
        expect(toast.error).toHaveBeenCalledWith("A job: Model timeout");

        handlers.onEvent({ type: "progress" }, { replay: false });
        expect(listener).toHaveBeenCalledTimes(3);
        window.removeEventListener(MATCH_SCORED, listener);
    });

    it.each([
        [{ status: "failed", error: "Out of memory" }, "error", "Out of memory"],
        [{ status: "failed" }, "error", "Scoring stopped."],
        [{ status: "done", scored: 0, failed: 0 }, "info", "Every job already has a match score."],
        [{ status: "done", scored: 4, failed: 0 }, "success", "Scoring finished — 4 scored."],
        [{ status: "done", scored: 4, failed: 2 }, "success", "Scoring finished — 4 scored, 2 failed."],
    ])("announces the finish %j", async (event, tone, message) => {
        const onFinished = vi.fn();
        renderHook(() => useScoringRun(onFinished));
        handlers.onFinished(event);
        expect(toast[tone]).toHaveBeenCalledWith(message);
        await waitFor(() => expect(onFinished).toHaveBeenCalled());
    });
});
