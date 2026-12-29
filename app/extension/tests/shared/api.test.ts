import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import * as api from "@/shared/api";
import { ApiError } from "@/shared/api";
import { readAccessToken, readPersisted, writeSession } from "@/shared/session";

import { jsonResponse, makeLogin } from "../support/fixtures";

type FetchMock = Mock<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>;

let fetchMock: FetchMock;

beforeEach(() => {
    fetchMock = vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>();
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "error").mockImplementation(() => undefined);
});

function call(index: number): { url: string; init: RequestInit; headers: Headers } {
    const args = fetchMock.mock.calls[index];
    if (!args) throw new Error(`no fetch call ${index}`);
    const [input, init = {}] = args;
    return { url: String(input), init, headers: new Headers(init.headers) };
}

describe("request building", () => {
    it("login posts JSON without a token and stores the session", async () => {
        fetchMock.mockResolvedValueOnce(jsonResponse(makeLogin()));
        const result = await api.login("applicant@example.com", "secret");

        const { url, init, headers } = call(0);
        expect(url).toBe("http://127.0.0.1:8000/api/account/login");
        expect(init.method).toBe("POST");
        expect(JSON.parse(String(init.body))).toEqual({ email: "applicant@example.com", password: "secret" });
        expect(headers.get("Content-Type")).toBe("application/json");
        expect(headers.get("Authorization")).toBeNull();

        expect(result.account.email).toBe("applicant@example.com");
        expect(await readAccessToken()).toBe("access-1");
    });

    it("sends the bearer token on authed calls, and no Content-Type without a body", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(jsonResponse([]));
        await api.listStaged();

        const { url, headers } = call(0);
        expect(url).toBe("http://127.0.0.1:8000/api/application?status=staged");
        expect(headers.get("Authorization")).toBe("Bearer access-1");
        expect(headers.get("Content-Type")).toBeNull();
    });

    it("builds named paths with the id last", async () => {
        await writeSession(makeLogin());
        fetchMock.mockImplementation(async () => jsonResponse({}));

        await api.getJob("job-9");
        await api.recordFill("app-1", [], [{ question: "Q", answer: null, answeredByUser: false }]);
        await api.setStatus("app-1", "applied", "note", true);

        expect(call(0).url).toBe("http://127.0.0.1:8000/api/job/getJob/job-9");
        expect(call(1).url).toBe("http://127.0.0.1:8000/api/application/fill/app-1");
        expect(JSON.parse(String(call(1).init.body))).toEqual({
            fieldsFilled: [],
            screeningAnswers: [{ question: "Q", answer: null, answeredByUser: false }],
        });
        expect(call(2).url).toBe("http://127.0.0.1:8000/api/application/status/app-1");
        expect(call(2).init.method).toBe("PATCH");
        expect(JSON.parse(String(call(2).init.body))).toEqual({ status: "applied", note: "note", confirmedByUser: true });
    });

    it("sends processCapture to the AI tier", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(jsonResponse({ parsed: true }));
        await api.processCapture("d1");
        expect(call(0).url).toBe("http://127.0.0.1:8001/api/capture/d1");
        expect(call(0).headers.get("Authorization")).toBe("Bearer access-1");
    });

    it("returns undefined for a 204", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(jsonResponse(null, 204));
        await expect(api.getProfile()).resolves.toBeUndefined();
    });
});

describe("refresh on 401", () => {
    it("swaps the token once and retries", async () => {
        await writeSession(makeLogin());
        fetchMock
            .mockResolvedValueOnce(jsonResponse({ detail: "expired" }, 401))
            .mockResolvedValueOnce(jsonResponse(makeLogin({ accessToken: "access-2" })))
            .mockResolvedValueOnce(jsonResponse({ id: "u1" }));

        await expect(api.getProfile()).resolves.toEqual({ id: "u1" });
        expect(call(1).url).toBe("http://127.0.0.1:8000/api/account/refresh");
        expect(JSON.parse(String(call(1).init.body))).toEqual({ refreshToken: "refresh-1" });
        expect(call(2).headers.get("Authorization")).toBe("Bearer access-2");
        expect(await readAccessToken()).toBe("access-2");
    });

    it("clears the session and asks to sign in again when refresh fails", async () => {
        await writeSession(makeLogin());
        fetchMock
            .mockResolvedValueOnce(jsonResponse({}, 401))
            .mockResolvedValueOnce(jsonResponse({}, 401));

        await expect(api.getProfile()).rejects.toMatchObject({ status: 401, message: expect.stringMatching(/Sign in again/) });
        expect(await readPersisted()).toBeNull();
        expect(await readAccessToken()).toBeNull();
    });

    it("does not try to refresh without a stored session", async () => {
        fetchMock.mockResolvedValueOnce(jsonResponse({}, 401));
        await expect(api.getProfile()).rejects.toBeInstanceOf(ApiError);
        expect(fetchMock).toHaveBeenCalledTimes(1);
    });
});

describe("error handling", () => {
    it("reads a resume with no tailored profile as none, and any other failure as a failure", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "none" }, 404));
        await expect(api.getTailoredProfile("r1")).resolves.toBeNull();
        expect(call(0).url).toBe("http://127.0.0.1:8000/api/tailored-profile/getTailoredProfile/r1");
        fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "down" }, 500));
        await expect(api.getTailoredProfile("r1")).rejects.toMatchObject({ status: 500 });
    });

    it("uses FastAPI's string detail and names the failing call", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Application not found" }, 404));

        const error = await api.getJob("missing").catch((cause: unknown) => cause);
        expect(error).toBeInstanceOf(ApiError);
        if (!(error instanceof ApiError)) return;
        expect(error.status).toBe(404);
        expect(error.path).toBe("GET /job/getJob/missing");
        expect(error.message).toBe("Application not found (GET /job/getJob/missing)");
    });

    it("flattens a 422 array to field: message", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(
            jsonResponse({ detail: [{ loc: ["body", "status"], msg: "bad value" }, { loc: [], msg: "other" }] }, 422),
        );
        await expect(api.setStatus("a", "applied", null, true)).rejects.toThrow(/^status: bad value; other/);
    });

    it("falls back to the status code when the body is not JSON", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(new Response("oops", { status: 500 }));
        await expect(api.getProfile()).rejects.toThrow(/The API returned 500/);
    });

    it("turns a network failure into a readable ApiError", async () => {
        fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
        await expect(api.login("a@example.com", "x")).rejects.toThrow(/Cannot reach http:\/\/127\.0\.0\.1:8000\/api/);
    });
});

describe("getResumePdf", () => {
    it("base64-encodes the bytes and reads the filename", async () => {
        await writeSession(makeLogin());
        fetchMock.mockResolvedValueOnce(
            new Response(new TextEncoder().encode("%PDF-1"), {
                headers: { "Content-Disposition": 'attachment; filename="base.pdf"' },
            }),
        );
        await expect(api.getResumePdf(null)).resolves.toEqual({ name: "base.pdf", base64: btoa("%PDF-1") });
        expect(call(0).headers.get("Authorization")).toBe("Bearer access-1");
    });

    it("throws when there is no base resume", async () => {
        fetchMock.mockResolvedValueOnce(new Response(null, { status: 404 }));
        await expect(api.getResumePdf(null)).rejects.toThrow(/No base resume/);
    });

    it("fetches the tailored resume for a job", async () => {
        fetchMock.mockResolvedValueOnce(new Response("%PDF-1"));
        await api.getResumePdf("job-1");
        expect(String(fetchMock.mock.calls[0]?.[0])).toMatch(/\/resume\/pdf\/job-1$/);
    });
});
