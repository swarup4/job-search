import { act, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import Page from "@/app/(app)/unprocessed/page";
import { countUnenriched, followActiveSteps, getJob, listUnenriched } from "@/services";
import { renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    countUnenriched: vi.fn(),
    followActiveSteps: vi.fn(),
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
    countUnenriched.mockResolvedValue(1);
    listUnenriched.mockResolvedValue({ jobs: [job], total: 1 });
    getJob.mockResolvedValue(job);

    renderWithStore(<Page />);
    expect(await screen.findByText("Platform Engineer")).toBeInTheDocument();
    await waitFor(() => expect(getJob).toHaveBeenCalledTimes(1));

    await act(async () => push([]));
    expect(getJob).toHaveBeenCalledTimes(2);
});
