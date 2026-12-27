import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import Page from "@/app/(app)/unprocessed/page";
import { EnrichmentProvider } from "@/component/Enrichment";
import { ApiError, followActiveSteps, followRun, getJob, listUnenriched, startRun } from "@/services";
import { processingChanged } from "@/store/processing/processingSlice";
import { STATUS, renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followActiveSteps: vi.fn(() => new Promise(() => {})),
    followRun: vi.fn(),
    startRun: vi.fn(),
    getJob: vi.fn(),
    listUnenriched: vi.fn(),
}));

afterEach(() => vi.clearAllMocks());

it("reads a job running elsewhere again on each push, not on a timer", async () => {
    let push;
    followActiveSteps.mockImplementation(({ onSteps }) => {
        push = onSteps;
        return new Promise(() => {});
    });
    const process = { state: "running", startedAt: new Date().toISOString(), finishedAt: null, error: null };
    const job = { id: "j1", title: "Platform Engineer", company: "Acme", processed: false, steps: { process } };
    listUnenriched.mockResolvedValue({ jobs: [job], total: 1 });
    getJob.mockResolvedValue(job);

    renderWithStore(<Page />, { status: { badges: { ...STATUS.badges, unprocessed: 1 } } });
    expect(screen.getByRole("button", { name: "Process all 1" })).toBeEnabled();
    expect(await screen.findByText("Platform Engineer")).toBeInTheDocument();
    await waitFor(() => expect(getJob).toHaveBeenCalledTimes(1));

    await act(async () => push([]));
    expect(getJob).toHaveBeenCalledTimes(2);
});

describe("rows follow the run in Redux", () => {
    const at = Date.parse("2026-12-24T10:00:00Z");
    const job = (id, more) => ({ id, title: `Job ${id}`, company: "Acme", processed: false, ...more });
    const row = (id) => within(screen.getByRole("link", { name: `Job ${id}` }).closest(".panel"));
    const running = {
        run: { id: "r1", status: "running", total: 4, atOnce: 2, startedAt: "2026-12-24T10:00:00Z", jobIds: ["j3"], results: [
            { type: "job_done", jobId: "j1", steps: { techStack: { ok: true } } },
            { type: "job_done", jobId: "j4", error: "model timed out" },
        ] },
        timeline: { j1: { startedAt: at, finishedAt: at + 60_000 }, j2: { startedAt: at, step: "techStack" }, j4: { startedAt: at, finishedAt: at + 5_000 } },
        error: null,
        watching: true,
    };

    it("shows each job's state on a page opened mid-run, and reads finished ones once", async () => {
        listUnenriched.mockResolvedValue({ jobs: ["j1", "j2", "j3", "j4", "j5"].map((id) => job(id)), total: 5 });
        getJob.mockImplementation(async (id) => job(id, id === "j1" ? { processed: true, techStack: ["Kafka"] } : {}));
        renderWithStore(<Page />, { status: {}, actions: [processingChanged(running)] });

        expect(await screen.findByText("Kafka")).toBeInTheDocument();
        expect(row("j1").getByText("Processed")).toBeInTheDocument();
        expect(row("j2").getByText("Reading the tech stack…")).toBeInTheDocument();
        expect(row("j3").getByText("Queued")).toBeInTheDocument();
        expect(row("j4").getByText("model timed out")).toBeInTheDocument();
        expect(row("j5").getByRole("button", { name: "Process" })).toBeInTheDocument();
        expect(getJob).toHaveBeenCalledTimes(2);
    });

    it("keeps a processed job processed once a new run replaces the one that did it", async () => {
        listUnenriched.mockResolvedValue({ jobs: [job("j1")], total: 1 });
        getJob.mockResolvedValue(job("j1", { processed: true, techStack: ["Kafka"] }));
        const { store } = renderWithStore(<Page />, { status: {}, actions: [processingChanged(running)] });
        await screen.findByText("Kafka");
        act(() => store.dispatch(processingChanged({ ...running, run: { ...running.run, id: "r2", results: [] }, timeline: {} })));
        expect(row("j1").getByText("Processed")).toBeInTheDocument();
    });

    it("queues a clicked job at once, and says why when it could not start", async () => {
        listUnenriched.mockResolvedValue({ jobs: [job("j1")], total: 1 });
        followRun.mockResolvedValue({ none: true });
        let refuse;
        startRun.mockReturnValue(new Promise((_, reject) => (refuse = reject)));
        renderWithStore(<EnrichmentProvider><Page /></EnrichmentProvider>, { status: {} });
        await userEvent.click(await screen.findByRole("button", { name: "Process" }));
        expect(row("j1").getByText("Queued")).toBeInTheDocument();
        await act(async () => refuse(new ApiError("Ollama is not running.")));
        expect(row("j1").getByText("Ollama is not running.")).toBeInTheDocument();
        expect(row("j1").getByRole("button", { name: "Retry" })).toBeInTheDocument();
    });
});
