import { describe, expect, it } from "vitest";

import { askWorker } from "@/shared/messages";

import { fakeChrome } from "../support/chrome";

describe("askWorker", () => {
    it("sends the request and unwraps an ok reply", async () => {
        const { sendMessage } = fakeChrome().runtime;
        sendMessage.mockResolvedValueOnce({ ok: true, value: { name: "Test Applicant" } });

        await expect(askWorker({ type: "signOut" })).resolves.toEqual({ name: "Test Applicant" });
        expect(sendMessage).toHaveBeenCalledWith({ type: "signOut" });
    });

    it("throws the worker's error message", async () => {
        fakeChrome().runtime.sendMessage.mockResolvedValueOnce({ ok: false, error: "Sign in again." });
        await expect(askWorker({ type: "context", tabId: 1 })).rejects.toThrow("Sign in again.");
    });

    it("throws when the worker does not reply", async () => {
        fakeChrome().runtime.sendMessage.mockResolvedValueOnce(undefined);
        await expect(askWorker({ type: "context", tabId: 1 })).rejects.toThrow(/did not respond/);
    });
});
