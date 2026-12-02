import { test as base, expect } from "@playwright/test";

import { fixture, mockApi } from "./mockApi";

export const SESSION_KEY = "jobpilot_session";

export function sessionFor(login = fixture("session")) {
    return {
        token: login.accessToken,
        refreshToken: login.refreshToken,
        user: { ...login.account },
    };
}

/** Puts the browser in a signed-in state before any page script runs. */
export async function signIn(page, session = sessionFor()) {
    await page.addInitScript(
        ([key, value]) => {
            if (!window.sessionStorage.getItem(key)) window.sessionStorage.setItem(key, value);
        },
        [SESSION_KEY, JSON.stringify(session)]
    );
}

// Dev-build chatter, plus the browser's own log line for a 404: the app reads "not there
// yet" (no default resume, no tailored resume) as a 404 by design, via orNull().
const NOISE = [
    /Download the React DevTools/i,
    /\[HMR\]/,
    /\[Fast Refresh\]/,
    /Failed to load resource: the server responded with a status of 404/,
];

export const test = base.extend({
    api: async ({ page }, use) => {
        const api = await mockApi(page);
        await use(api);
        expect(api.unmatched, "every API call should be mocked").toEqual([]);
    },
    consoleErrors: async ({ page }, use) => {
        const errors = [];
        page.on("console", (message) => {
            if (message.type() !== "error") return;
            const text = message.text();
            if (NOISE.some((re) => re.test(text))) return;
            errors.push(text);
        });
        page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
        await use(errors);
    },
});

export { expect, fixture };
