import axios from "axios";
import MockAdapter from "axios-mock-adapter";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
    AI_URL,
    API_URL,
    ApiError,
    aiInstance,
    axiosInstance,
    freshToken,
    orNull,
    ERROR_SHOWN,
    reportError,
} from "@/lib/axiosInstance";
import { readSession } from "@/lib/session";
import { inAnHour, jwt, signedInSession } from "../support";

let api;
let ai;
let bare;

beforeEach(() => {
    api = new MockAdapter(axiosInstance);
    ai = new MockAdapter(aiInstance);
    bare = new MockAdapter(axios);
    bare.onPost(`${API_URL}/errorLog`).reply(204);
    window.history.replaceState(null, "", "/search");
});

afterEach(() => {
    api.restore();
    ai.restore();
    bare.restore();
});

async function failureOf(promise) {
    try {
        await promise;
    } catch (error) {
        return error;
    }
    throw new Error("expected the call to reject");
}

function shownErrors() {
    const shown = [];
    window.addEventListener(ERROR_SHOWN, (event) => shown.push(event.detail));
    return shown;
}

const errorLogPosts = () => bare.history.post.filter((r) => r.url === `${API_URL}/errorLog`);

describe("base URLs", () => {
    it("default to the local API and AI tier", () => {
        expect(API_URL).toBe("http://127.0.0.1:8000/api");
        expect(AI_URL).toBe("http://127.0.0.1:8001/api");
        expect(axiosInstance.defaults.baseURL).toBe(API_URL);
        expect(aiInstance.defaults.baseURL).toBe(AI_URL);
        expect(axiosInstance.defaults.timeout).toBe(15000);
    });
});

describe("success", () => {
    it("unwraps response.data", async () => {
        api.onGet("/job/getJob/1").reply(200, { id: "1", title: "Engineer" });
        await expect(axiosInstance.get("/job/getJob/1")).resolves.toEqual({ id: "1", title: "Engineer" });
    });

    it("unwraps on the AI instance too", async () => {
        ai.onGet("/settings").reply(200, { models: {} });
        await expect(aiInstance.get("/settings")).resolves.toEqual({ models: {} });
    });

    it("sends the bearer token when signed in", async () => {
        const { token } = signedInSession();
        api.onGet("/status").reply(200, {});
        await axiosInstance.get("/status");
        expect(api.history.get[0].headers.Authorization).toBe(`Bearer ${token}`);
    });

    it("sends no Authorization header when signed out", async () => {
        api.onGet("/status").reply(200, {});
        await axiosInstance.get("/status");
        expect(api.history.get[0].headers.Authorization).toBeUndefined();
    });
});

describe("failures become one ApiError", () => {
    it("uses FastAPI's detail string for a domain error", async () => {
        api.onPost("/match/selection/1").reply(409, { detail: "Choose keywords first." });
        const error = await failureOf(axiosInstance.post("/match/selection/1", {}));
        expect(error).toBeInstanceOf(ApiError);
        expect(error.name).toBe("ApiError");
        expect(error.message).toBe("Choose keywords first.");
        expect(error.status).toBe(409);
        expect(error.url).toBe("/match/selection/1");
        expect(error.isOffline).toBe(false);
        expect(error.cause).toBeDefined();
    });

    it("flattens a 422 detail array to field: message, dropping the location prefix", async () => {
        api.onPost("/account/signup").reply(422, {
            detail: [
                { loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" },
                { loc: ["body", "profile", "links", 0, "value"], msg: "Field required", type: "missing" },
                { loc: ["body"], msg: "Body is malformed", type: "x" },
                { msg: "No location at all", type: "x" },
            ],
        });
        const error = await failureOf(axiosInstance.post("/account/signup", {}));
        expect(error.status).toBe(422);
        expect(error.message).toBe(
            "email: value is not a valid email address; profile.links.0.value: Field required; Body is malformed; No location at all"
        );
    });

    it("falls back to the status when there is no detail", async () => {
        api.onGet("/status").reply(503, "Service Unavailable");
        const error = await failureOf(axiosInstance.get("/status"));
        expect(error.message).toBe("The API returned 503.");
        expect(error.status).toBe(503);
    });

    it("ignores a detail that is neither a string nor an array", async () => {
        api.onGet("/status").reply(500, { detail: { nested: true } });
        expect((await failureOf(axiosInstance.get("/status"))).message).toBe("The API returned 500.");
    });

    it("explains an unreachable API and marks the error offline", async () => {
        api.onGet("/status").networkError();
        const error = await failureOf(axiosInstance.get("/status"));
        expect(error.message).toBe(`Cannot reach the API at ${API_URL}. Is the server running?`);
        expect(error.status).toBeNull();
        expect(error.isOffline).toBe(true);
    });

    it("names the AI tier's own URL when it is the one unreachable", async () => {
        ai.onGet("/settings").networkError();
        expect((await failureOf(aiInstance.get("/settings"))).message).toBe(
            `Cannot reach the API at ${AI_URL}. Is the server running?`
        );
    });

    it("explains a timeout", async () => {
        api.onGet("/status").timeout();
        const error = await failureOf(axiosInstance.get("/status"));
        expect(error.message).toBe("The API did not respond in time.");
        expect(error.status).toBeNull();
    });

    it("reads the detail out of a JSON error returned to a blob request", async () => {
        const body = new Blob([JSON.stringify({ detail: "pdflatex failed." })], { type: "application/json" });
        api.onGet("/resume/pdf/1").reply(500, body);
        const error = await failureOf(axiosInstance.get("/resume/pdf/1", { responseType: "blob" }));
        expect(error.message).toBe("pdflatex failed.");
    });

    it("falls back to the status for a blob error that is not JSON after all", async () => {
        const body = new Blob(["<html>oops</html>"], { type: "application/json" });
        api.onGet("/resume/pdf/1").reply(502, body);
        expect((await failureOf(axiosInstance.get("/resume/pdf/1", { responseType: "blob" }))).message).toBe(
            "The API returned 502."
        );
    });
});

describe("orNull", () => {
    it("passes a value through", async () => {
        await expect(orNull(Promise.resolve({ id: 1 }))).resolves.toEqual({ id: 1 });
    });

    it("turns a 404 into null", async () => {
        api.onGet("/match/getMatch/1").reply(404, { detail: "No match." });
        await expect(orNull(axiosInstance.get("/match/getMatch/1"))).resolves.toBeNull();
    });

    it.each([400, 401, 403, 409, 422, 500, 503])("still throws a %i", async (status) => {
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(401);
        api.onGet("/match/getMatch/1").reply(status, { detail: `failed with ${status}` });
        const error = await failureOf(orNull(axiosInstance.get("/match/getMatch/1")));
        expect(error).toBeInstanceOf(ApiError);
        expect(error.status).toBe(status);
    });

    it("still throws when the API is unreachable", async () => {
        api.onGet("/match/getMatch/1").networkError();
        const error = await failureOf(orNull(axiosInstance.get("/match/getMatch/1")));
        expect(error.status).toBeNull();
    });

    it("does not swallow a non-ApiError that happens to carry status 404", async () => {
        const plain = Object.assign(new Error("not ours"), { status: 404 });
        await expect(orNull(Promise.reject(plain))).rejects.toBe(plain);
    });
});

describe("session expiry", () => {
    it("refreshes once on a 401 and replays the request with the new token", async () => {
        signedInSession();
        const renewed = jwt(inAnHour());
        bare.onPost(`${API_URL}/account/refresh`).reply(200, { accessToken: renewed, refreshToken: "refresh-2" });
        api.onGet("/status").replyOnce(401).onGet("/status").reply(200, { ok: true });

        await expect(axiosInstance.get("/status")).resolves.toEqual({ ok: true });
        expect(api.history.get).toHaveLength(2);
        expect(api.history.get[1].headers.Authorization).toBe(`Bearer ${renewed}`);
        expect(JSON.parse(bare.history.post[0].data)).toEqual({ refreshToken: "refresh-1" });
        expect(readSession()).toMatchObject({ token: renewed, refreshToken: "refresh-2" });
    });

    it("shares one refresh between requests failing together", async () => {
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(200, {
            accessToken: jwt(inAnHour()),
            refreshToken: "refresh-2",
        });
        api.onGet(/\/a|\/b|\/c/).replyOnce(401).onGet(/\/a|\/b|\/c/).replyOnce(401).onGet(/\/a|\/b|\/c/).replyOnce(401);
        api.onGet(/\/a|\/b|\/c/).reply(200, "ok");

        await Promise.all([axiosInstance.get("/a"), axiosInstance.get("/b"), axiosInstance.get("/c")]);
        expect(bare.history.post.filter((r) => r.url.endsWith("/account/refresh"))).toHaveLength(1);
    });

    it("retries only once, so a second 401 ends the session", async () => {
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(200, {
            accessToken: jwt(inAnHour()),
            refreshToken: "refresh-2",
        });
        api.onGet("/status").reply(401, { detail: "Not authenticated" });

        const error = await failureOf(axiosInstance.get("/status"));
        expect(error.status).toBe(401);
        expect(api.history.get).toHaveLength(2);
        expect(readSession()).toBeNull();
    });

    it("clears the session when the refresh token is rejected", async () => {
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(401);
        api.onGet("/status").reply(401, { detail: "Token expired" });

        const error = await failureOf(axiosInstance.get("/status"));
        expect(error.message).toBe("Token expired");
        expect(readSession()).toBeNull();
    });

    it("does not try to refresh without a refresh token", async () => {
        signedInSession({ refreshToken: null });
        api.onGet("/status").reply(401, { detail: "Not authenticated" });
        await failureOf(axiosInstance.get("/status"));
        expect(bare.history.post.filter((r) => r.url.endsWith("/account/refresh"))).toHaveLength(0);
    });

    it("leaves the session alone on a 401 while already on the login page", async () => {
        window.history.replaceState(null, "", "/login");
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(401);
        api.onPost("/account/login").reply(401, { detail: "Invalid email or password." });

        const error = await failureOf(axiosInstance.post("/account/login", {}));
        expect(error.message).toBe("Invalid email or password.");
        expect(readSession()).not.toBeNull();
    });

    it("leaves the session alone on a 403", async () => {
        signedInSession();
        api.onGet("/status").reply(403, { detail: "Forbidden" });
        await failureOf(axiosInstance.get("/status"));
        expect(readSession()).not.toBeNull();
    });
});

describe("freshToken", () => {
    it("is null when signed out", async () => {
        await expect(freshToken()).resolves.toBeNull();
    });

    it("returns a token that is not close to expiry unchanged", async () => {
        const { token } = signedInSession();
        await expect(freshToken()).resolves.toBe(token);
        expect(bare.history.post).toHaveLength(0);
    });

    it("renews a token expiring within the margin before using it", async () => {
        signedInSession({ token: jwt(Math.floor(Date.now() / 1000) + 30) });
        const renewed = jwt(inAnHour());
        bare.onPost(`${API_URL}/account/refresh`).reply(200, { accessToken: renewed, refreshToken: "refresh-2" });
        await expect(freshToken()).resolves.toBe(renewed);
    });

    it("keeps the old token when the renewal fails", async () => {
        const { token } = signedInSession({ token: jwt(Math.floor(Date.now() / 1000) + 30) });
        bare.onPost(`${API_URL}/account/refresh`).reply(500);
        await expect(freshToken()).resolves.toBe(token);
    });

    it("sends an unreadable token as it is", async () => {
        signedInSession({ token: "opaque-token" });
        await expect(freshToken()).resolves.toBe("opaque-token");
    });

    it("renews proactively before a request leaves", async () => {
        signedInSession({ token: jwt(Math.floor(Date.now() / 1000) - 10) });
        const renewed = jwt(inAnHour());
        bare.onPost(`${API_URL}/account/refresh`).reply(200, { accessToken: renewed, refreshToken: "refresh-2" });
        api.onGet("/status").reply(200, {});
        await axiosInstance.get("/status");
        expect(api.history.get[0].headers.Authorization).toBe(`Bearer ${renewed}`);
    });
});

describe("error log", () => {
    it("reports a client-visible failure with its request context", async () => {
        const { token } = signedInSession();
        api.onPost("/job/search").reply(422, { detail: "Bad filter." });
        const shown = shownErrors();
        await failureOf(axiosInstance.post("/job/search", {}));

        const [post] = errorLogPosts();
        expect(post.headers.Authorization).toBe(`Bearer ${token}`);
        // Shown and saved under one id, so reading the log back does not list it twice.
        expect(shown).toMatchObject([{ message: "Bad filter.", source: "web", reported: true }]);
        expect(JSON.parse(post.data)).toEqual({
            id: shown[0].id,
            message: "Bad filter.",
            detail: null,
            context: { method: "POST", url: `${API_URL}/job/search`, status: 422, page: "/search" },
        });
    });

    it.each([
        ["a 404", 404],
        ["a 401", 401],
    ])("does not report %s", async (_, status) => {
        signedInSession();
        bare.onPost(`${API_URL}/account/refresh`).reply(401);
        api.onGet("/status").reply(status, {});
        const shown = shownErrors();
        await failureOf(axiosInstance.get("/status"));
        expect(errorLogPosts()).toHaveLength(0);
        expect(shown).toEqual([]);
    });

    it("shows the API server's own 500 but does not save it again", async () => {
        signedInSession();
        api.onGet("/status").reply(500, { detail: "Internal server error." });
        const shown = shownErrors();
        await failureOf(axiosInstance.get("/status"));
        expect(errorLogPosts()).toHaveLength(0);
        expect(shown).toMatchObject([{ message: "Internal server error.", source: "server", context: { status: 500 } }]);
    });

    it("reports an AI tier 500, which the API server never saw", async () => {
        signedInSession();
        ai.onPost("/tailoring/1").reply(500, { detail: "Model crashed." });
        await failureOf(aiInstance.post("/tailoring/1"));
        expect(JSON.parse(errorLogPosts()[0].data).context.url).toBe(`${AI_URL}/tailoring/1`);
    });

    it("does not report a failure of the error log itself", async () => {
        signedInSession();
        api.onGet("/errorLog").reply(422, { detail: "Bad limit." });
        await failureOf(axiosInstance.get("/errorLog"));
        expect(errorLogPosts()).toHaveLength(0);
    });

    it("reportError sends nothing when signed out", () => {
        reportError({ message: "boom" });
        expect(errorLogPosts()).toHaveLength(0);
    });

    it("reportError truncates long messages and details", async () => {
        signedInSession();
        reportError({ message: "m".repeat(5000), detail: "d".repeat(30000), context: { page: "/x" } });
        await vi.waitFor(() => expect(errorLogPosts()).toHaveLength(1));
        const body = JSON.parse(errorLogPosts()[0].data);
        expect(body.message).toHaveLength(2000);
        expect(body.detail).toHaveLength(20000);
        expect(body.context).toEqual({ page: "/x" });
    });

    it("reportError never throws when the log is unreachable", async () => {
        signedInSession();
        bare.reset();
        bare.onPost(`${API_URL}/errorLog`).networkError();
        expect(() => reportError({ message: "boom" })).not.toThrow();
        await new Promise((resolve) => setTimeout(resolve, 0));
    });
});
