import { describe, expect, it } from "vitest";

import reducer, {
    selectAuthStatus,
    selectIsAuthenticated,
    selectUser,
    sessionRestored,
    signedIn,
    signedOut,
    userChanged,
} from "@/store/auth/authSlice";
import { readSession } from "@/lib/session";

const session = {
    token: "access-1",
    refreshToken: "refresh-1",
    user: { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" },
};
const initial = reducer(undefined, { type: "@@init" });
const wrap = (auth) => ({ auth });

describe("authSlice", () => {
    it("starts undecided", () => {
        expect(initial).toEqual({ status: "unknown", user: null });
        expect(selectIsAuthenticated(wrap(initial))).toBe(false);
    });

    it("restores a stored session", () => {
        sessionStorage.setItem("jobpilot_session", JSON.stringify(session));
        const state = reducer(initial, sessionRestored());
        expect(state).toEqual({ status: "authenticated", user: session.user });
        expect(selectIsAuthenticated(wrap(state))).toBe(true);
    });

    it("restores to anonymous when nothing is stored", () => {
        expect(reducer(initial, sessionRestored())).toEqual({ status: "anonymous", user: null });
    });

    it("treats a stored session without a token as anonymous", () => {
        sessionStorage.setItem("jobpilot_session", JSON.stringify({ user: session.user }));
        expect(reducer(initial, sessionRestored()).status).toBe("anonymous");
    });

    it("signedIn stores the session and the user", () => {
        const state = reducer(initial, signedIn(session));
        expect(state).toEqual({ status: "authenticated", user: session.user });
        expect(readSession()).toEqual(session);
    });

    it("signedOut clears the stored session", () => {
        const state = reducer(reducer(initial, signedIn(session)), signedOut());
        expect(state).toEqual({ status: "anonymous", user: null });
        expect(readSession()).toBeNull();
    });

    it("userChanged merges into the user and the stored copy", () => {
        let state = reducer(initial, signedIn(session));
        state = reducer(state, userChanged({ name: "Renamed User", role: "Lead" }));
        expect(selectUser(wrap(state))).toEqual({ ...session.user, name: "Renamed User", role: "Lead" });
        expect(readSession()).toEqual({ ...session, user: { ...session.user, name: "Renamed User", role: "Lead" } });
    });

    it("userChanged does not invent a stored session", () => {
        const state = reducer(initial, userChanged({ name: "X" }));
        expect(state.user).toEqual({ name: "X" });
        expect(readSession()).toBeNull();
    });

    it("exposes the status", () => {
        expect(selectAuthStatus(wrap(initial))).toBe("unknown");
    });
});
