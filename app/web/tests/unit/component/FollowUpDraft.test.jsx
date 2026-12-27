import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DraftFollowUps, FollowUpDraft } from "@/component/FollowUpDraft";
import { followRun, resolveFollowUp, startRun } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    followRun: vi.fn(),
    resolveFollowUp: vi.fn(),
    startRun: vi.fn(),
}));

const row = { id: "a1", followUpDraft: { subject: "Engineer role", body: "Hello Acme", reason: "Quiet for 9 days." } };

beforeEach(() => vi.clearAllMocks());

describe("FollowUpDraft", () => {
    it.each([
        ["I sent it", true],
        ["Discard", false],
    ])("%s is recorded only when pressed", async (label, sent) => {
        resolveFollowUp.mockResolvedValue({});
        const onResolved = vi.fn();
        render(<FollowUpDraft row={row} onResolved={onResolved} />);
        expect(screen.getByText("Hello Acme")).toBeInTheDocument();
        expect(resolveFollowUp).not.toHaveBeenCalled();

        await userEvent.click(screen.getByRole("button", { name: label }));
        expect(resolveFollowUp).toHaveBeenCalledWith("a1", sent);
        expect(onResolved).toHaveBeenCalled();
    });
});

describe("DraftFollowUps", () => {
    it("shows nothing when no application is due", () => {
        const { container } = render(<DraftFollowUps due={0} onFinished={() => {}} />);
        expect(container).toBeEmptyDOMElement();
    });

    it("runs the agent and says why one was left undrafted", async () => {
        const run = { id: "r1", status: "running", total: 1, results: [] };
        startRun.mockResolvedValue(run);
        followRun.mockImplementation(async (_, { onEvent }) => {
            onEvent({ type: "run_started", run });
            onEvent({
                type: "job_done", jobId: "j1", applicationId: "a1", title: "Engineer", company: "Acme",
                outcome: "waiting", reason: "They asked for two weeks.",
            });
            onEvent({ type: "run_done", status: "done", drafted: 0 });
        });
        const onFinished = vi.fn();
        render(<DraftFollowUps due={1} onFinished={onFinished} />);
        await userEvent.click(screen.getByRole("button", { name: "Draft 1 follow-up" }));
        expect(startRun).toHaveBeenCalledWith("followup", undefined);
        expect(await screen.findByText(/They asked for two weeks/)).toBeInTheDocument();
        expect(onFinished).toHaveBeenCalled();
    });
});
