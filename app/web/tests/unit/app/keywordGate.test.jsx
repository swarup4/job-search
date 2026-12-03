import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import KeywordsPage from "@/app/(app)/jobs/[id]/keywords/page";
import { toast } from "@/component/ui/toast";
import { ApiError, getJob, getMatch, getStatus, recordSelection, skipSelection } from "@/services";
import { renderWithStore } from "../render";
import { navigation, router } from "../next.js";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    getJob: vi.fn(),
    getMatch: vi.fn(),
    getStatus: vi.fn(),
    recordSelection: vi.fn(),
    skipSelection: vi.fn(),
}));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const job = { id: "j1", title: "Platform Engineer", company: "Example Corp" };
const missing = [
    { key: "graphql", label: "GraphQL", mentions: 3, evidence: "Experience with GraphQL APIs" },
    { key: "kubernetes", label: "Kubernetes", mentions: 1, evidence: "Run services on Kubernetes" },
    { key: "terraform", label: "Terraform", mentions: 2, evidence: "Infrastructure as code with Terraform" },
];
const match = (overrides = {}) => ({
    score: 72,
    modelName: "local-model",
    review: { state: "pending", selectedKeys: [] },
    present: [{ label: "Python" }, { label: "MongoDB" }],
    missing,
    risks: [{ key: "visa", title: "Visa sponsorship", detail: "The posting says no sponsorship." }],
    ...overrides,
});

const checkboxes = () => screen.getAllByRole("checkbox");

async function renderGate(m = match()) {
    getJob.mockResolvedValue(job);
    getMatch.mockResolvedValue(m);
    getStatus.mockResolvedValue(null);
    const view = renderWithStore(<KeywordsPage />, { user: { id: "u1", name: "Test User", email: "user@example.com" } });
    await screen.findByRole("heading", { name: "Choose what goes into your resume" });
    return view;
}

beforeEach(() => {
    navigation.params = { id: "j1" };
    navigation.search = "from=shortlist";
});

describe("keyword gate (FR-2.5, FR-7.3)", () => {
    it("loads the job and its match", async () => {
        await renderGate();
        expect(getJob).toHaveBeenCalledWith("j1");
        expect(getMatch).toHaveBeenCalledWith("j1");
        expect(screen.getByText("Scored by local-model")).toBeInTheDocument();
    });

    it("renders with no missing keyword pre-checked", async () => {
        await renderGate();
        expect(checkboxes()).toHaveLength(missing.length);
        for (const box of checkboxes()) expect(box).toHaveAttribute("aria-checked", "false");
        expect(screen.getByText("Nothing selected yet")).toBeInTheDocument();
        expect(screen.getByText("none selected by default")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Tailor resume/ })).toBeDisabled();
    });

    it("does not pre-check keys the server already lists while the review is pending", async () => {
        await renderGate(match({ review: { state: "pending", selectedKeys: ["graphql", "kubernetes"] } }));
        for (const box of checkboxes()) expect(box).toHaveAttribute("aria-checked", "false");
    });

    it("has no select-all or bulk-approve control", async () => {
        await renderGate();
        const bulk = /select all|check all|choose all|approve all|accept all|bulk|all keywords/i;
        expect(screen.queryAllByRole("button", { name: bulk })).toEqual([]);
        expect(screen.queryAllByRole("checkbox", { name: bulk })).toEqual([]);
        expect(screen.queryAllByRole("link", { name: bulk })).toEqual([]);
        expect(screen.queryByText(bulk)).toBeNull();
    });

    it("offers no checkbox for keywords already present or for risk flags", async () => {
        await renderGate();
        expect(screen.getByText("Python")).toBeInTheDocument();
        expect(screen.getByText("read-only")).toBeInTheDocument();
        expect(screen.getByText("not selectable")).toBeInTheDocument();
        const riskPanel = screen.getByRole("heading", { name: "Risk flags" }).closest(".panel");
        expect(within(riskPanel).queryByRole("checkbox")).toBeNull();
        expect(within(riskPanel).queryByRole("button")).toBeNull();
    });

    it("toggles a keyword on and off", async () => {
        await renderGate();
        await userEvent.click(screen.getByRole("button", { name: /GraphQL/ }));
        expect(checkboxes()[0]).toHaveAttribute("aria-checked", "true");
        expect(screen.getByRole("button", { name: /Tailor with 1 selected/ })).toBeEnabled();
        await userEvent.click(screen.getByRole("button", { name: /GraphQL/ }));
        expect(checkboxes()[0]).toHaveAttribute("aria-checked", "false");
        expect(screen.getByRole("button", { name: /Tailor resume/ })).toBeDisabled();
    });

    it("sends exactly the two keywords chosen and moves to the preview", async () => {
        recordSelection.mockResolvedValue({});
        await renderGate();
        await userEvent.click(screen.getByRole("button", { name: /GraphQL/ }));
        await userEvent.click(screen.getByRole("button", { name: /Terraform/ }));
        expect(screen.getByText("keywords selected")).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: /Tailor with 2 selected/ }));

        await waitFor(() => expect(router.push).toHaveBeenCalledWith("/jobs/j1/preview?from=shortlist"));
        expect(recordSelection).toHaveBeenCalledTimes(1);
        const [jobId, keys] = recordSelection.mock.calls[0];
        expect(jobId).toBe("j1");
        expect([...keys].sort()).toEqual(["graphql", "terraform"]);
        expect(skipSelection).not.toHaveBeenCalled();
        expect(getStatus).toHaveBeenCalled();
    });

    it("keeps the choice on screen when the server refuses it", async () => {
        recordSelection.mockRejectedValue(new ApiError("selectedKeys: not offered", { status: 422 }));
        await renderGate();
        await userEvent.click(screen.getByRole("button", { name: /Kubernetes/ }));
        await userEvent.click(screen.getByRole("button", { name: /Tailor with 1 selected/ }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("selectedKeys: not offered"));
        expect(router.push).not.toHaveBeenCalled();
        expect(checkboxes()[1]).toHaveAttribute("aria-checked", "true");
        expect(screen.getByRole("button", { name: /Tailor with 1 selected/ })).toBeEnabled();
    });

    it("skipping sends no keywords and returns to where the user came from", async () => {
        skipSelection.mockResolvedValue({});
        await renderGate();
        await userEvent.click(screen.getByRole("button", { name: "Skip this job" }));
        await waitFor(() => expect(router.push).toHaveBeenCalledWith("/shortlist"));
        expect(skipSelection).toHaveBeenCalledWith("j1");
        expect(recordSelection).not.toHaveBeenCalled();
    });

    it("skipping from anywhere else returns to Search", async () => {
        navigation.search = "";
        skipSelection.mockResolvedValue({});
        await renderGate();
        await userEvent.click(screen.getByRole("button", { name: "Skip this job" }));
        await waitFor(() => expect(router.push).toHaveBeenCalledWith("/search"));
    });

    it("shows an answered review read-only, and choosing again starts from nothing checked", async () => {
        await renderGate(match({ review: { state: "selected", selectedKeys: ["graphql", "kubernetes"] } }));
        expect(screen.getByText("You chose 2 keywords")).toBeInTheDocument();
        for (const button of screen.getAllByRole("button", { name: /GraphQL|Kubernetes|Terraform/ })) {
            expect(button).toBeDisabled();
        }
        expect(screen.queryByRole("button", { name: /Tailor/ })).toBeNull();
        for (const box of checkboxes()) expect(box).toHaveAttribute("aria-checked", "false");

        await userEvent.click(screen.getByRole("button", { name: "Choose again" }));
        for (const box of checkboxes()) expect(box).toHaveAttribute("aria-checked", "false");
        expect(screen.getByRole("button", { name: /Tailor resume/ })).toBeDisabled();
        expect(screen.getByRole("button", { name: /GraphQL/ })).toBeEnabled();
    });

    it("shows a skipped review", async () => {
        await renderGate(match({ review: { state: "skipped", selectedKeys: [] } }));
        expect(screen.getByText("You skipped this job")).toBeInTheDocument();
    });

    it("invents nothing for a job that has not been scored", async () => {
        getJob.mockResolvedValue(job);
        getMatch.mockResolvedValue(null);
        getStatus.mockResolvedValue(null);
        renderWithStore(<KeywordsPage />);
        expect(await screen.findByRole("heading", { name: "Not scored yet" })).toBeInTheDocument();
        expect(screen.queryByRole("checkbox")).toBeNull();
        expect(screen.queryByRole("button", { name: /Tailor/ })).toBeNull();
    });

    it("says so when the job is gone", async () => {
        getJob.mockResolvedValue(null);
        getMatch.mockResolvedValue(null);
        renderWithStore(<KeywordsPage />);
        expect(await screen.findByText("This job no longer exists.")).toBeInTheDocument();
    });

    it("shows a readable error when loading fails", async () => {
        getJob.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        getMatch.mockResolvedValue(null);
        renderWithStore(<KeywordsPage />);
        expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
        expect(screen.queryByRole("checkbox")).toBeNull();
    });

    it("links back to the job, keeping the section", async () => {
        await renderGate();
        expect(screen.getByRole("link", { name: "Back to job" })).toHaveAttribute("href", "/jobs/j1?from=shortlist");
    });
});
