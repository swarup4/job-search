import { render, renderHook } from "@testing-library/react";
import { Provider } from "react-redux";

import { makeStore } from "@/store/store";
import { signedIn } from "@/store/auth/authSlice";
import { statusLoaded } from "@/store/status/statusSlice";

export const STATUS = {
    badges: { keywordSelections: 0, nextJobId: null, shortlisted: 0, staged: 0, pending: 0, unprocessed: 0, processed: 0 },
    pipeline: { new: 0, shortlisted: 0, staged: 0, applied: 0, interview: 0 },
    jobs: { total: 0, unscored: 0, analyzed: 0 },
    discovery: { lastRunAt: null, companies: 0, ok: 0, failed: 0, blocked: 0, newJobs: 0 },
    profile: { indexedChunks: 0, pendingChunks: 0, lastIndexedAt: null, hasDefaultResume: false },
    serverTime: null,
};

/** A real store, optionally signed in and with a status already loaded. */
export function setupStore({ user, status, actions = [] } = {}) {
    const store = makeStore();
    if (user) store.dispatch(signedIn({ token: "t", refreshToken: "r", user }));
    if (status) store.dispatch(statusLoaded({ ...STATUS, ...status }));
    for (const action of actions) store.dispatch(action);
    return store;
}

export function renderWithStore(ui, options = {}) {
    const store = options.store ?? setupStore(options);
    const wrapper = ({ children }) => <Provider store={store}>{children}</Provider>;
    return { store, ...render(ui, { wrapper }) };
}

export function renderHookWithStore(hook, options = {}) {
    const store = options.store ?? setupStore(options);
    const wrapper = ({ children }) => <Provider store={store}>{children}</Provider>;
    return { store, ...renderHook(hook, { wrapper }) };
}
