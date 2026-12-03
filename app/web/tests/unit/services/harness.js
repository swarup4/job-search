import MockAdapter from "axios-mock-adapter";
import { afterEach, beforeEach } from "vitest";

import { aiInstance, axiosInstance } from "@/lib/axiosInstance";

/** Mocks both instances; every request answers 200 with `reply` unless a test says otherwise. */
export function useMockApi(reply = { ok: true }) {
    const mocks = {};
    beforeEach(() => {
        mocks.api = new MockAdapter(axiosInstance);
        mocks.ai = new MockAdapter(aiInstance);
        mocks.api.onAny().reply(200, reply);
        mocks.ai.onAny().reply(200, reply);
    });
    afterEach(() => {
        mocks.api.restore();
        mocks.ai.restore();
    });
    return mocks;
}

/** The single request a mock saw, normalised for assertions. */
export function onlyRequest(mock) {
    // v2 keeps every request in history itself, with per-method views alongside.
    const all = [...mock.history];
    if (all.length !== 1) throw new Error(`expected exactly one request, saw ${all.length}`);
    const [config] = all;
    return {
        method: config.method.toUpperCase(),
        url: config.url,
        params: config.params,
        body: config.data === undefined || config.data === null ? config.data : JSON.parse(config.data),
        timeout: config.timeout,
        responseType: config.responseType,
    };
}
