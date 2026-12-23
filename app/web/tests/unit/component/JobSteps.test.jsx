import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { JobSteps } from "@/component/Analysis";
import { getJobSteps } from "@/services";

vi.mock("@/services", async (importOriginal) => ({ ...(await importOriginal()), getJobSteps: vi.fn(), followActiveSteps: vi.fn(() => new Promise(() => {})) }));

const WAITING = { state: "waiting", startedAt: null, finishedAt: null, error: null };

afterEach(() => vi.clearAllMocks());

describe("JobSteps", () => {
    it("draws each step from its record, with a failure's reason", async () => {
        getJobSteps.mockResolvedValue({
            process: { state: "done", startedAt: "2026-12-07T04:00:00Z", finishedAt: "2026-12-07T04:01:05Z", error: null },
            match: { state: "failed", startedAt: "2026-12-07T04:02:00Z", finishedAt: "2026-12-07T04:02:10Z", error: "no description" },
            tailor: WAITING,
            interviewPrep: WAITING,
        });
        render(<JobSteps jobId="j1" />);

        expect(await screen.findByText("A step did not finish")).toBeInTheDocument();
        expect(screen.getByText("1:05")).toBeInTheDocument();
        expect(screen.getByText("no description")).toBeInTheDocument();
        for (const label of ["Process", "Match", "Resume tailor", "Interview prep"]) {
            expect(screen.getByText(label)).toBeInTheDocument();
        }
    });

    it("still shows a running step after a reload", async () => {
        const running = {
            process: { state: "running", startedAt: new Date(Date.now() - 30_000).toISOString(), finishedAt: null, error: null },
            match: WAITING,
            tailor: WAITING,
            interviewPrep: WAITING,
        };
        getJobSteps.mockResolvedValue(running);
        const first = render(<JobSteps jobId="j1" />);
        expect(await screen.findByText("Working on this job")).toBeInTheDocument();
        first.unmount();

        render(<JobSteps jobId="j1" />);
        expect(await screen.findByText("Working on this job")).toBeInTheDocument();
        expect(screen.getByText(/Step 1 of 4/)).toBeInTheDocument();
    });

    it("shows nothing for a job no step has touched", async () => {
        getJobSteps.mockResolvedValue({ process: WAITING, match: WAITING, tailor: WAITING, interviewPrep: WAITING });
        const { container } = render(<JobSteps jobId="j1" />);
        await waitFor(() => expect(getJobSteps).toHaveBeenCalled());
        expect(container).toBeEmptyDOMElement();
    });
});
