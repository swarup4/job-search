import { describe, expect, it } from "vitest";

import { login, signup, updateAccount } from "@/services/auth";
import { onlyRequest, useMockApi } from "./harness";

const account = {
    accessToken: "access-1",
    refreshToken: "refresh-1",
    account: { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer", extra: "dropped" },
};
const session = {
    token: "access-1",
    refreshToken: "refresh-1",
    user: { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" },
};

const mocks = useMockApi(account);

describe("auth service", () => {
    it("login posts the credentials and shapes a session", async () => {
        await expect(login({ email: "user@example.com", password: "secret123" })).resolves.toEqual(session);
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "POST",
            url: "/account/login",
            body: { email: "user@example.com", password: "secret123" },
        });
    });

    it("signup sends only name, email and password, and signs in from its own answer", async () => {
        await expect(
            signup({ name: "Test User", email: "user@example.com", password: "secret123", confirm: "secret123" })
        ).resolves.toEqual(session);
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "POST",
            url: "/account/signup",
            body: { name: "Test User", email: "user@example.com", password: "secret123" },
        });
    });

    it("updateAccount patches only what changed", async () => {
        await updateAccount({ role: "Lead" });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PATCH",
            url: "/account/updateAccount",
            body: { role: "Lead" },
        });
    });

    it("login surfaces the server's message on bad credentials", async () => {
        mocks.api.reset();
        mocks.api.onPost("/account/login").reply(401, { detail: "Invalid email or password." });
        await expect(login({ email: "x@example.com", password: "nope" })).rejects.toMatchObject({
            status: 401,
            message: "Invalid email or password.",
        });
    });
});
