import { describe, expect, it, vi } from "vitest";

import { AI_URL, ApiError } from "@/lib/axiosInstance";
import { followRun, startRun, stopRun } from "@/services/runs";
import { signedInSession } from "../support";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi({ id: "run-1", status: "running" });

/** A streaming Response whose body arrives in the given pieces. */
function streamOf(pieces, init = { status: 200 }) {
    const encoder = new TextEncoder();
    const body = new ReadableStream({
        start(controller) {
            for (const piece of pieces) controller.enqueue(encoder.encode(piece));
            controller.close();
        },
    });
    return new Response(body, init);
}

describe("startRun / stopRun", () => {
    it("starts a run of the given kind on the AI tier with its body", async () => {
        await startRun("analysis", { jobIds: ["j1"] });
        expect(onlyRequest(mocks.ai)).toMatchObject({
            method: "POST",
            url: "/runs/analysis/start",
            body: { jobIds: ["j1"] },
        });
    });

    it("starts a run with no body", async () => {
        await startRun("scoring");
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "POST", url: "/runs/scoring/start" });
    });

    it("stops a run", async () => {
        await stopRun("enrichment");
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "POST", url: "/runs/enrichment/stop" });
    });
});

describe("followRun", () => {
    it("parses server-sent events across chunk boundaries, skipping comments", async () => {
        const { token } = signedInSession();
        const fetch = vi.fn().mockResolvedValue(
            streamOf([
                ": keep-alive\n\n",
                'id: 1\nevent: message\ndata: {"type":"run_started","run":{"id":"r"}}\n\nid: 2\nda',
                'ta: {"type":"progress","total":3}\n\n',
                'id: 3\ndata: {"type":"run_done","status":"done"}\n\n',
            ])
        );
        vi.stubGlobal("fetch", fetch);
        const onEvent = vi.fn();

        await followRun("scoring", { onEvent });

        expect(fetch).toHaveBeenCalledWith(`${AI_URL}/runs/scoring/events`, {
            headers: { Accept: "text/event-stream", Authorization: `Bearer ${token}` },
            signal: undefined,
        });
        expect(onEvent.mock.calls).toEqual([
            [{ type: "run_started", run: { id: "r" } }, 1],
            [{ type: "progress", total: 3 }, 2],
            [{ type: "run_done", status: "done" }, 3],
        ]);
    });

    it("resumes after the last event id", async () => {
        signedInSession();
        const fetch = vi.fn().mockResolvedValue(streamOf([]));
        vi.stubGlobal("fetch", fetch);
        await followRun("discovery", { onEvent: vi.fn(), lastEventId: 7 });
        expect(fetch.mock.calls[0][1].headers["Last-Event-ID"]).toBe("7");
    });

    it("answers { none: true } on 204", async () => {
        signedInSession();
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
        await expect(followRun("scoring", { onEvent: vi.fn() })).resolves.toEqual({ none: true });
    });

    it("throws the AI tier's detail on an error status", async () => {
        signedInSession();
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue(Response.json({ detail: "No such run kind." }, { status: 404 }))
        );
        const failure = await followRun("bogus", { onEvent: vi.fn() }).catch((e) => e);
        expect(failure).toBeInstanceOf(ApiError);
        expect(failure).toMatchObject({ message: "No such run kind.", status: 404 });
    });

    it("falls back to the status when the error body is not JSON", async () => {
        signedInSession();
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 502 })));
        await expect(followRun("scoring", { onEvent: vi.fn() })).rejects.toMatchObject({
            message: "The AI tier returned 502.",
            status: 502,
        });
    });

    it("explains an unreachable AI tier", async () => {
        signedInSession();
        vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
        await expect(followRun("scoring", { onEvent: vi.fn() })).rejects.toMatchObject({
            message: `Cannot reach the AI tier at ${AI_URL}. Is it running?`,
            status: null,
        });
    });

    it("returns quietly when aborted", async () => {
        signedInSession();
        vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("aborted", "AbortError")));
        await expect(followRun("scoring", { onEvent: vi.fn() })).resolves.toBeUndefined();
    });
});
