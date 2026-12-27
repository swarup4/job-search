import { act, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Sidebar } from "@/layout/Sidebar";
import { followActiveSteps, getStatus, getTierSettings } from "@/services";
import { expected } from "@/lib/progress";
import { processingChanged } from "@/store/processing/processingSlice";
import { STATUS, renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followRun: vi.fn().mockResolvedValue({ none: true }),
    followActiveSteps: vi.fn(),
    getStatus: vi.fn().mockResolvedValue(null),
    getTierSettings: vi.fn(),
}));

afterEach(() => vi.clearAllMocks());

/** A stream that pushes one list and stays open. */
const pushes = (steps) =>
    followActiveSteps.mockImplementation(({ onSteps }) => {
        onSteps(steps);
        return new Promise(() => {});
    });

describe("Sidebar agents", () => {
    it("shows a step running from its record, with its job", async () => {
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        pushes([
            {
                jobId: "j1",
                step: "process",
                title: "Platform Engineer",
                company: "Acme",
                state: "running",
                startedAt: new Date(Date.now() - 20_000).toISOString(),
                finishedAt: null,
                error: null,
            },
        ]);
        renderWithStore(<Sidebar />);

        expect(await screen.findByText(/Platform Engineer · Acme/)).toBeInTheDocument();
        expect(screen.getByText("running")).toBeInTheDocument();
    });

    it("shows a step that just failed with its reason", async () => {
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        pushes([
            {
                jobId: "j2",
                step: "match",
                title: "Analyst",
                company: "Globex",
                state: "failed",
                startedAt: "2026-12-07T04:00:00Z",
                finishedAt: "2026-12-07T04:01:00Z",
                error: "no word from the AI tier",
            },
        ]);
        renderWithStore(<Sidebar />, { status: {} });

        expect(await screen.findByText("Analyst · Globex: no word from the AI tier")).toBeInTheDocument();
        expect(screen.getByText("failed")).toBeInTheDocument();
    });

    it("counts unprocessed and processed jobs, read again on each push", async () => {
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        const counts = (unprocessed, processed) => ({ ...STATUS, badges: { ...STATUS.badges, unprocessed, processed } });
        getStatus.mockResolvedValueOnce(counts(31, 14)).mockResolvedValueOnce(counts(30, 15));
        pushes([]);
        renderWithStore(<Sidebar />);

        expect(await screen.findByRole("link", { name: /Unprocessed\s*31/ })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: /Process jobs\s*14/ })).toBeInTheDocument();
        const { onSteps } = followActiveSteps.mock.calls[0][0];
        await act(async () => onSteps([]));
        expect(screen.getByRole("link", { name: /Unprocessed\s*30/ })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: /Process jobs\s*15/ })).toBeInTheDocument();
    });

    it("shows the whole processing run, not the job in hand's guess", async () => {
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        pushes([]);
        const ago = (ms) => Date.now() - ms;
        const processing = {
            run: {
                id: "r1", status: "running", total: 5, atOnce: 2, startedAt: new Date(ago(300_000)).toISOString(), jobIds: [],
                results: [{ type: "job_done", jobId: "j1", steps: {} }],
            },
            timeline: {
                j1: { title: "Analyst", startedAt: ago(300_000), finishedAt: ago(240_000) },
                j2: { title: "Platform Engineer", company: "Acme", startedAt: ago(200_000) },
                j3: { title: "Tester", company: "Globex", startedAt: ago(100_000) },
            },
            error: null,
            watching: true,
        };
        const { store } = renderWithStore(<Sidebar />, { status: {}, actions: [processingChanged(processing)] });

        expect(screen.getByText("1 of 5")).toBeInTheDocument();
        expect(screen.getByText("Platform Engineer · Acme · 1 more · 5:00 elapsed · ~2:00 left")).toBeInTheDocument();

        const run = {
            ...processing.run,
            status: "done",
            finishedAt: new Date().toISOString(),
            results: [...processing.run.results, { type: "job_done", jobId: "j2", error: "timed out" }],
            total: 2,
        };
        act(() => store.dispatch(processingChanged({ ...processing, run })));
        expect(screen.getByText(/Done · 1 jobs in 5:0\d · 1 failed/)).toHaveClass("text-risk-ink");
    });

    it("learns how long a match takes, once each, and not from one that skipped the model", async () => {
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        const done = { step: "match", state: "done", error: null, note: null, startedAt: "2026-12-24T10:00:00Z" };
        const steps = [
            { ...done, jobId: "j1", finishedAt: "2026-12-24T10:03:20Z" },
            { ...done, jobId: "j2", finishedAt: "2026-12-24T10:00:01Z", note: "not compared: no skills" },
        ];
        pushes(steps);
        renderWithStore(<Sidebar />);
        await act(async () => followActiveSteps.mock.calls[0][0].onSteps([...steps]));
        expect(expected("match", 90_000)).toEqual({ ms: 200_000, runs: 1 });
    });
});
