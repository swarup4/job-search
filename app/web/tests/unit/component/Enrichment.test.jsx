import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EnrichJobs, EnrichmentProgress, EnrichmentProvider, useEnrichment } from "@/component/Enrichment";
import { toast } from "@/component/ui/toast";
import { ApiError, followRun, startRun } from "@/services";
import { renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followRun: vi.fn(),
    startRun: vi.fn(),
}));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const runOf = (id) => ({ id, status: "running", mode: "all", jobIds: [], results: [], total: 3, atOnce: 1, startedAt: "2026-12-24T10:00:00Z" });
const past = (event) => ({ ...event, replay: true });
const startedEvent = (id) => ({ type: "run_started", run: runOf(id) });
const jobDone = (jobId) => ({ type: "job_done", jobId, title: jobId, steps: {} });
const runDone = { type: "run_done", status: "done", error: null, enriched: 3, failed: 0, remaining: 0, finishedAt: "2026-12-24T10:05:00Z" };

/** Streams that stay open: `streams[n]` is the nth one, with `send` and `signal`. */
let streams;
let hidden;

function setHidden(next) {
    hidden = next;
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
}

const send = (n, ...events) => act(async () => events.forEach((event, i) => streams[n].onEvent(event, i + 1)));
const settle = () => act(() => vi.advanceTimersByTimeAsync(200));

function PageWithBar() {
    return <EnrichmentProgress enrichment={useEnrichment()} />;
}

function Button() {
    return <EnrichJobs enrichment={useEnrichment()} />;
}

const mount = () => renderWithStore(<EnrichmentProvider><PageWithBar /></EnrichmentProvider>);

beforeEach(() => {
    vi.useFakeTimers();
    streams = [];
    hidden = false;
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
    followRun.mockImplementation((_kind, { onEvent, signal }) => {
        streams.push({ onEvent, signal });
        return new Promise(() => {});
    });
});

afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.clearAllMocks();
});

describe("EnrichmentProvider", () => {
    it("restores a run going when the app opens, and says when it ends", async () => {
        mount();
        await send(0, past(startedEvent("r1")), past(jobDone("j1")));
        expect(screen.queryByText(/Processing jobs/)).toBeNull();
        await settle();
        expect(screen.getByText("Processing jobs · 1 of 3")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Stop after this one" })).toBeInTheDocument();

        await send(0, jobDone("j2"), jobDone("j3"), runDone);
        expect(screen.queryByText(/jobs/)).toBeNull();
        expect(toast.success).toHaveBeenCalledExactlyOnceWith("Done: 3 jobs processed.");
    });

    it("shows nothing for a run that ended before the app opened", async () => {
        const { store } = mount();
        await send(0, past(startedEvent("r1")), past(jobDone("j1")), past(runDone));
        await settle();
        expect(store.getState().processing.run).toBeNull();
        expect(toast.success).not.toHaveBeenCalled();
    });

    it("keeps the run while the page showing it changes", async () => {
        const { rerender } = mount();
        await send(0, past(startedEvent("r1")));
        await settle();
        rerender(<EnrichmentProvider><p>another page</p></EnrichmentProvider>);
        await send(0, jobDone("j1"));
        rerender(<EnrichmentProvider><PageWithBar /></EnrichmentProvider>);
        expect(screen.getByText("Processing jobs · 1 of 3")).toBeInTheDocument();
        expect(streams).toHaveLength(1);
    });

    it("lets go of the stream in a hidden tab, and catches up on return", async () => {
        mount();
        await send(0, past(startedEvent("r1")), past(jobDone("j1")));
        await settle();

        setHidden(true);
        expect(streams[0].signal.aborted).toBe(true);
        setHidden(false);
        await send(1, past(startedEvent("r1")));
        // Mid-replay the count must not drop back to 0.
        expect(screen.getByText("Processing jobs · 1 of 3")).toBeInTheDocument();
        await send(1, past(jobDone("j1")), past(jobDone("j2")), past(jobDone("j3")), past(runDone));
        expect(screen.queryByText(/jobs/)).toBeNull();
        expect(toast.success).toHaveBeenCalledTimes(1);

        setHidden(true);
        setHidden(false);
        await send(2, past(startedEvent("r1")), past(runDone));
        expect(toast.success).toHaveBeenCalledTimes(1);
    });

    it("says so when the run ended, and was deleted, while the tab was hidden", async () => {
        const { store } = mount();
        await send(0, startedEvent("r1"));
        await settle();
        setHidden(true);
        followRun.mockResolvedValueOnce({ none: true });
        setHidden(false);
        await settle();
        expect(store.getState().processing.run).toBeNull();
        expect(toast.info).toHaveBeenCalledExactlyOnceWith("Processing ended while you were away.");
    });

    it("follows the new run when the old one ended as a job was queued into it", async () => {
        let actions;
        function Grab() {
            actions = useEnrichment();
            return null;
        }
        const { store } = renderWithStore(<EnrichmentProvider><Grab /></EnrichmentProvider>);
        await send(0, past(startedEvent("r1")));
        await settle();
        startRun.mockResolvedValue(runOf("r2"));
        await act(() => actions.process(["j9"]));
        expect(streams).toHaveLength(2);
        await send(1, past(startedEvent("r2")));
        await settle();
        expect(store.getState().processing.run.id).toBe("r2");
    });

    it("keeps the panel, with the reason, when the run itself failed", async () => {
        mount();
        await send(0, past(startedEvent("r1")));
        await settle();
        await send(0, { ...runDone, status: "failed", error: "Ollama stopped answering." });
        expect(screen.getByText("Ollama stopped answering.")).toBeInTheDocument();
    });

    it("says why Process all could not start", async () => {
        renderWithStore(<EnrichmentProvider><Button /></EnrichmentProvider>, { status: { badges: { unprocessed: 2 } } });
        startRun.mockRejectedValue(new ApiError("Ollama is not running."));
        await act(async () => screen.getByRole("button", { name: "Process all 2" }).click());
        expect(toast.error).toHaveBeenCalledWith("Ollama is not running.");
    });
});
