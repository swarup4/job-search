import { describe, expect, it } from "vitest";

import {
    clearSession,
    readAccessToken,
    readAccount,
    readPersisted,
    writeSession,
} from "@/shared/session";

import { fakeChrome } from "../support/chrome";
import { makeLogin } from "../support/fixtures";

describe("session storage", () => {
    it("reads null before sign-in", async () => {
        expect(await readAccessToken()).toBeNull();
        expect(await readPersisted()).toBeNull();
        expect(await readAccount()).toBeNull();
    });

    it("keeps the access token in session storage only, and the refresh token + account in local", async () => {
        const login = makeLogin();
        await writeSession(login);
        const { session, local } = fakeChrome().storage;

        expect(session.data.get("accessToken")).toBe("access-1");
        expect(local.data.get("session")).toEqual({ refreshToken: "refresh-1", account: login.account });
        expect([...local.data.keys()]).not.toContain("accessToken");
        expect(JSON.stringify([...local.data.values()])).not.toContain("access-1");

        expect(await readAccessToken()).toBe("access-1");
        expect(await readAccount()).toEqual(login.account);
    });

    it("clears both on sign-out", async () => {
        await writeSession(makeLogin());
        await clearSession();
        expect(await readAccessToken()).toBeNull();
        expect(await readPersisted()).toBeNull();
    });
});
