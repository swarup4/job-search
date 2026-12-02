import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import reducer, { selectStatus, statusLoaded } from "@/store/status/statusSlice";
import { signedOut } from "@/store/auth/authSlice";

const payload = {
    badges: { keywordSelections: 2, nextJobId: "j1", shortlisted: 3, staged: 1, pending: 3 },
    pipeline: { new: 10, shortlisted: 3, staged: 1, applied: 4, interview: 1 },
    jobs: { total: 20, unscored: 5, analyzed: 15 },
    discovery: { lastRunAt: "2026-01-01T00:00:00Z", companies: 4, ok: 3, failed: 1, blocked: 0, newJobs: 6 },
    profile: { indexedChunks: 12, pendingChunks: 0, lastIndexedAt: null, hasDefaultResume: true },
    serverTime: "2026-01-01T00:00:00Z",
};

describe("statusSlice", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date("2026-01-01T00:00:05Z"));
    });
    afterEach(() => vi.useRealTimers());

    it("starts at zeros with no sync time", () => {
        const state = reducer(undefined, { type: "@@init" });
        expect(state.syncedAt).toBeNull();
        expect(state.badges).toEqual({ keywordSelections: 0, nextJobId: null, shortlisted: 0, staged: 0, pending: 0 });
        expect(state.pipeline).toEqual({ new: 0, shortlisted: 0, staged: 0, applied: 0, interview: 0 });
    });

    it("statusLoaded replaces every section and stamps the sync time", () => {
        const state = reducer(undefined, statusLoaded(payload));
        expect(state).toEqual({ ...payload, syncedAt: Date.now() });
        expect(selectStatus({ status: state })).toBe(state);
    });

    it("ignores fields the server adds that the store does not know", () => {
        const state = reducer(undefined, statusLoaded({ ...payload, surprise: true }));
        expect(state).not.toHaveProperty("surprise");
    });

    it("resets on sign-out so the next account never sees these numbers", () => {
        const loaded = reducer(undefined, statusLoaded(payload));
        expect(reducer(loaded, signedOut())).toEqual(reducer(undefined, { type: "@@init" }));
    });
});
