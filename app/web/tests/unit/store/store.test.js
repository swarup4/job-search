import { describe, expect, it } from "vitest";

import { makeStore } from "@/store/store";
import { signedIn } from "@/store/auth/authSlice";

describe("makeStore", () => {
    it("builds a fresh store with every slice", () => {
        const store = makeStore();
        expect(Object.keys(store.getState()).sort()).toEqual(["auth", "errorLog", "processing", "profile", "status"]);
    });

    it("never shares state between stores", () => {
        const a = makeStore();
        const b = makeStore();
        a.dispatch(
            signedIn({ token: "t", refreshToken: "r", user: { id: "u1", name: "A", email: "a@example.com", role: "" } })
        );
        expect(a.getState().auth.status).toBe("authenticated");
        expect(b.getState().auth.status).toBe("unknown");
    });
});
