import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Sidebar } from "@/layout/Sidebar";
import { followActiveSteps, getTierSettings } from "@/services";
import { renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followRun: vi.fn().mockResolvedValue({ none: true }),
    followActiveSteps: vi.fn(),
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
});
