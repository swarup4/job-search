import { describe, expect, it } from "vitest";

import {
    getBoard,
    getBoardColumn,
    getShortlist,
    getSubmittedRecord,
    getTracker,
    resolveFollowUp,
    setApplicationStatus,
    setShortlisted,
    shortlistJob,
    unshortlistJob,
} from "@/services/application";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("application service", () => {
    it.each([
        ["getTracker", () => getTracker(), { method: "GET", url: "/application/tracker" }],
        ["getBoard", () => getBoard(5), { method: "GET", url: "/application/board", params: { limit: 5 } }],
        [
            "getBoardColumn",
            () => getBoardColumn("applied", { skip: 5, limit: 5 }),
            { method: "GET", url: "/application/board/applied", params: { skip: 5, limit: 5 } },
        ],
        ["getShortlist", () => getShortlist(), { method: "GET", url: "/application/shortlist" }],
        ["shortlistJob", () => shortlistJob("j1"), { method: "POST", url: "/application/shortlist/j1" }],
        ["unshortlistJob", () => unshortlistJob("j1"), { method: "DELETE", url: "/application/shortlist/j1" }],
        ["getSubmittedRecord", () => getSubmittedRecord("a1"), { method: "GET", url: "/application/submitted/a1" }],
        [
            "resolveFollowUp",
            () => resolveFollowUp("a1", true),
            { method: "POST", url: "/application/resolveFollowUp/a1" },
        ],
    ])("%s", async (_, call, expected) => {
        await call();
        expect(onlyRequest(mocks.api)).toMatchObject(expected);
    });

    it("setShortlisted picks the call from the flag", async () => {
        await setShortlisted("j1", true);
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "POST", url: "/application/shortlist/j1" });
        mocks.api.resetHistory();
        await setShortlisted("j1", false);
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "DELETE", url: "/application/shortlist/j1" });
    });

    it("setApplicationStatus defaults confirmedByUser to false", async () => {
        await setApplicationStatus("a1", "interview", { note: "Phone screen", round: 1 });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PATCH",
            url: "/application/status/a1",
            body: { status: "interview", note: "Phone screen", round: 1, confirmedByUser: false },
        });
    });

    it("setApplicationStatus passes the user's explicit submit confirmation", async () => {
        await setApplicationStatus("a1", "applied", { confirmedByUser: true });
        expect(onlyRequest(mocks.api).body).toEqual({ status: "applied", confirmedByUser: true });
    });
});
