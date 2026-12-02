import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import PipelinePage from "@/app/(app)/page";
import { ApiError, getBoard } from "@/services";
import { STATUS, renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    getBoard: vi.fn(),
    getStatus: vi.fn().mockResolvedValue(null),
}));

const column = (cards = []) => ({ count: cards.length, cards });
const board = {
    columns: {
        new: column([{ id: "j1", title: "Platform Engineer", company: "Example Corp", location: "Springfield", score: 72, reviewState: "pending" }]),
        shortlisted: column([{ id: "j2", title: "Data Engineer", company: "Acme Widgets", location: "Shelbyville", score: null }]),
        staged: column(),
        applied: column(),
        interview: column(),
    },
};

function renderBoard(badges) {
    getBoard.mockResolvedValue(board);
    return renderWithStore(<PipelinePage />, {
        status: { badges: { ...STATUS.badges, ...badges }, pipeline: { ...STATUS.pipeline, new: 1, shortlisted: 1 } },
    });
}

describe("Pipeline board", () => {
    it("renders each column with its cards", async () => {
        renderBoard({});
        expect(await screen.findByRole("heading", { name: "Platform Engineer" })).toBeInTheDocument();
        for (const label of ["New", "Reviewed", "Tailored", "Applied", "Interview"]) {
            expect(screen.getByRole("heading", { name: label })).toBeInTheDocument();
        }
        expect(screen.getByText("Keywords await you")).toBeInTheDocument();
        expect(screen.getByRole("heading", { name: "Data Engineer" })).toBeInTheDocument();
    });

    it("shows the API's message when the board cannot load", async () => {
        getBoard.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        renderWithStore(<PipelinePage />);
        expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
    });
});

describe("Pending your review surface", () => {
    it("shows when keyword selections and staged applications wait", async () => {
        renderBoard({ keywordSelections: 2, staged: 1, nextJobId: "j1" });
        expect(await screen.findByText("Pending your review")).toBeInTheDocument();
        expect(screen.getByText("2 keyword selections · 1 application to submit. Nothing moves forward without you.")).toBeInTheDocument();
        expect(screen.getByText("3")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: /Select keywords/ })).toHaveAttribute("href", "/jobs/j1/keywords?from=board");
        expect(screen.getByRole("link", { name: "Review applications" })).toHaveAttribute("href", "/applications");
    });

    it("uses singular wording for one item", async () => {
        renderBoard({ keywordSelections: 1, nextJobId: "j1" });
        expect(await screen.findByText("1 keyword selection. Nothing moves forward without you.")).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Review applications" })).toBeNull();
    });

    it("leads to a single review, never a bulk approval", async () => {
        renderBoard({ keywordSelections: 4, staged: 2, nextJobId: "j1" });
        await screen.findByText("Pending your review");
        expect(screen.queryAllByRole("button", { name: /approve|select all|accept all|bulk/i })).toEqual([]);
        expect(screen.queryAllByRole("link", { name: /approve|all/i })).toEqual([]);
    });

    it("is hidden when nothing waits", async () => {
        renderBoard({});
        await screen.findByRole("heading", { name: "Platform Engineer" });
        expect(screen.queryByText("Pending your review")).toBeNull();
    });

    it("is hidden before the status has loaded", async () => {
        getBoard.mockResolvedValue(board);
        renderWithStore(<PipelinePage />);
        await screen.findByRole("heading", { name: "Platform Engineer" });
        expect(screen.queryByText("Pending your review")).toBeNull();
    });
});
