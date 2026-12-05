import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { COLUMNS, usePipeline } from "@/hooks/usePipeline";
import { ApiError, getBoard, getBoardColumn } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    getBoard: vi.fn(),
    getBoardColumn: vi.fn(),
}));

const NOW = new Date("2026-03-01T12:00:00Z");
const card = (overrides) => ({
    id: "j1",
    title: "Engineer",
    company: "Example Corp",
    location: "Springfield",
    source: "linkedin",
    discoveredAt: new Date(NOW.getTime() - 2 * 3600_000).toISOString(),
    score: 72,
    ...overrides,
});
const emptyColumn = { count: 0, cards: [] };
const board = (columns) => ({
    columns: { new: emptyColumn, shortlisted: emptyColumn, staged: emptyColumn, applied: emptyColumn, interview: emptyColumn, ...columns },
});

describe("usePipeline", () => {
    beforeEach(() => {
        vi.useFakeTimers({ toFake: ["Date"] });
        vi.setSystemTime(NOW);
    });
    afterEach(() => vi.useRealTimers());

    it("declares the five columns in board order", () => {
        expect(COLUMNS.map((c) => c.key)).toEqual(["new", "shortlisted", "staged", "applied", "interview"]);
        expect(COLUMNS.map((c) => c.label)).toEqual(["New", "Reviewed", "Tailored", "Applied", "Interview"]);
    });

    it("loads five cards per column and reshapes them for JobCard", async () => {
        getBoard.mockResolvedValue(board({ new: { count: 1, cards: [card()] } }));
        const { result } = renderHook(() => usePipeline());
        expect(result.current.status).toBe("loading");
        await waitFor(() => expect(result.current.status).toBe("ready"));

        expect(getBoard).toHaveBeenCalledWith(5);
        expect(result.current.columns.new).toEqual({
            count: 1,
            cards: [
                {
                    id: "j1",
                    company: "Example Corp",
                    role: "Engineer",
                    match: 72,
                    scored: true,
                    gate: null,
                    deadlineAt: null,
                    expiredAt: null,
                    location: "Springfield",
                    since: "2h ago · LinkedIn",
                    flag: null,
                    file: null,
                    strong: false,
                },
            ],
        });
    });

    it("marks an unscored card", async () => {
        getBoard.mockResolvedValue(board({ new: { count: 1, cards: [card({ score: null })] } }));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));
        expect(result.current.columns.new.cards[0]).toMatchObject({ match: 0, scored: false });
    });

    it.each([
        ["a gated job, with its risk", { gate: "seniority", risk: "Too senior", reviewState: "pending" }, { kind: "risk", text: "Too senior" }],
        ["a gated job with no risk text", { gate: "seniority" }, { kind: "risk", text: "Set aside" }],
        ["a pending keyword choice, before any risk", { reviewState: "pending", risk: "Visa" }, { kind: "attention", text: "Keywords await you" }],
        ["a plain risk", { risk: "Visa" }, { kind: "risk", text: "Visa" }],
    ])("flags %s", async (_, overrides, flag) => {
        getBoard.mockResolvedValue(board({ new: { count: 1, cards: [card(overrides)] } }));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));
        expect(result.current.columns.new.cards[0].flag).toEqual(flag);
    });

    it("shows the tailored file name in the Tailored column", async () => {
        getBoard.mockResolvedValue(
            board({ staged: { count: 1, cards: [card({ texPath: "/data/resumes/j1/v3.tex" })] } })
        );
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));
        expect(result.current.columns.staged.cards[0].file).toBe("v3.tex");
    });

    it("shows interview activity instead of discovery time, and no source", async () => {
        getBoard.mockResolvedValue(
            board({
                interview: {
                    count: 2,
                    cards: [
                        card({ id: "a", lastActivityNote: "Panel on Friday" }),
                        card({ id: "b", lastActivityAt: new Date(NOW.getTime() - 3 * 86400_000).toISOString() }),
                    ],
                },
            })
        );
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));
        const [a, b] = result.current.columns.interview.cards;
        expect([a.location, a.since]).toEqual(["Springfield", "Panel on Friday"]);
        expect(b.since).toBe("Interview · 3d ago");
        expect(a.strong).toBe(true);
    });

    it("reports an API failure with its message", async () => {
        getBoard.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("error"));
        expect(result.current.error).toBe("Database unavailable");
    });

    it("uses a generic message for an unexpected failure", async () => {
        getBoard.mockRejectedValue(new TypeError("x is undefined"));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("error"));
        expect(result.current.error).toBe("Could not load the pipeline.");
    });

    it("loadMore appends the next page of one column", async () => {
        getBoard.mockResolvedValue(board({ new: { count: 7, cards: [card({ id: "a" })] } }));
        getBoardColumn.mockResolvedValue([card({ id: "b" }), card({ id: "c" })]);
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));

        await act(() => result.current.loadMore("new", 1));
        expect(getBoardColumn).toHaveBeenCalledWith("new", { skip: 1, limit: 5 });
        expect(result.current.columns.new.cards.map((c) => c.id)).toEqual(["a", "b", "c"]);
        expect(result.current.columns.new.loadingMore).toBe(false);
        expect(result.current.columns.new.count).toBe(7);
    });

    it("loadMore keeps the cards and reports its own error", async () => {
        getBoard.mockResolvedValue(board({ new: { count: 7, cards: [card({ id: "a" })] } }));
        getBoardColumn.mockRejectedValue(new ApiError("Timed out", { status: 504 }));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));

        await act(() => result.current.loadMore("new", 1));
        expect(result.current.columns.new.cards).toHaveLength(1);
        expect(result.current.columns.new.error).toBe("Timed out");
        expect(result.current.columns.new.loadingMore).toBe(false);
    });

    it("loads once even when the effect fires twice (strict mode)", async () => {
        getBoard.mockResolvedValue(board({}));
        const { result } = renderHook(() => usePipeline(), { reactStrictMode: true });
        await waitFor(() => expect(result.current.status).toBe("ready"));
        expect(getBoard).toHaveBeenCalledTimes(1);
    });

    it("reload fetches again", async () => {
        getBoard.mockResolvedValue(board({}));
        const { result } = renderHook(() => usePipeline());
        await waitFor(() => expect(result.current.status).toBe("ready"));
        await act(() => result.current.reload());
        expect(getBoard).toHaveBeenCalledTimes(2);
    });
});
