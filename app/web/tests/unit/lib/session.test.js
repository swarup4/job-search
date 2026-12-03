import { afterEach, describe, expect, it, vi } from "vitest";

import {
    clearSession,
    readRefreshToken,
    readSession,
    readToken,
    writeSession,
    writeTokens,
} from "@/lib/session";

const KEY = "jobpilot_session";
const session = {
    token: "access-1",
    refreshToken: "refresh-1",
    user: { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" },
};

describe("session", () => {
    afterEach(() => sessionStorage.clear());

    it("reads null when nothing is stored", () => {
        expect(readSession()).toBeNull();
        expect(readToken()).toBeNull();
        expect(readRefreshToken()).toBeNull();
    });

    it("round-trips a session through sessionStorage under one key", () => {
        writeSession(session);
        expect(JSON.parse(sessionStorage.getItem(KEY))).toEqual(session);
        expect(readSession()).toEqual(session);
        expect(readToken()).toBe("access-1");
        expect(readRefreshToken()).toBe("refresh-1");
    });

    it("clears the session", () => {
        writeSession(session);
        clearSession();
        expect(sessionStorage.getItem(KEY)).toBeNull();
        expect(readSession()).toBeNull();
    });

    it("treats corrupt storage as signed out rather than throwing", () => {
        sessionStorage.setItem(KEY, "{not json");
        expect(readSession()).toBeNull();
        expect(readToken()).toBeNull();
    });

    it("treats storage that throws on access as signed out", () => {
        vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
            throw new Error("SecurityError");
        });
        expect(readSession()).toBeNull();
    });

    it("returns null tokens for a session missing them", () => {
        writeSession({ user: session.user });
        expect(readToken()).toBeNull();
        expect(readRefreshToken()).toBeNull();
    });

    it("replaces both tokens and keeps the user", () => {
        writeSession(session);
        writeTokens({ token: "access-2", refreshToken: "refresh-2" });
        expect(readSession()).toEqual({ ...session, token: "access-2", refreshToken: "refresh-2" });
    });

    it("does not create a session out of a refresh when signed out", () => {
        writeTokens({ token: "access-2", refreshToken: "refresh-2" });
        expect(readSession()).toBeNull();
    });
});

describe("session on the server", () => {
    it("reads null when there is no window", () => {
        vi.stubGlobal("window", undefined);
        expect(readSession()).toBeNull();
    });
});
