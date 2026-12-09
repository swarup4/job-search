"use client";

import { useSyncExternalStore } from "react";

/** "1:21", "0:07", "12:03" — a duration in milliseconds as minutes and seconds. */
export function clock(ms) {
    const seconds = Math.max(0, Math.round(ms / 1000));
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** "about 2 min 40 s", "about 40 s" — a time-left estimate, rounded to 10 s. */
export function roughly(ms) {
    const seconds = Math.max(10, Math.round(ms / 10000) * 10);
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    if (!minutes) return `about ${rest} s`;
    return rest ? `about ${minutes} min ${rest} s` : `about ${minutes} min`;
}

/** An event's `at` stamp, or now for events from a server that does not stamp them. */
export function stampOf(event) {
    const at = event?.at ? Date.parse(event.at) : NaN;
    return Number.isNaN(at) ? Date.now() : at;
}

/** Average of what has finished, times what is left; null until one item has finished. */
export function timeLeft(durations, remaining) {
    if (!durations.length || remaining <= 0) return null;
    return (durations.reduce((sum, ms) => sum + ms, 0) / durations.length) * remaining;
}

// Single long calls (tailor, re-index, interview prep, cuts): no events while they run,
// so progress is time against how long the last few took on this machine. Kept outside
// React so the sidebar and a page opened later see the same call.

const HISTORY_KEY = "jobpilot:durations";
const KEEP = 6;

let activities = {};
const listeners = new Set();

function publish(key, change) {
    activities = { ...activities, [key]: { ...activities[key], ...change } };
    for (const listener of listeners) listener();
}

function history() {
    try {
        return JSON.parse(window.localStorage.getItem(HISTORY_KEY) ?? "{}");
    } catch {
        return {};
    }
}

function remember(key, ms) {
    const all = history();
    all[key] = [...(all[key] ?? []), Math.round(ms)].slice(-KEEP);
    try {
        window.localStorage.setItem(HISTORY_KEY, JSON.stringify(all));
    } catch {
        // Private mode or a full store: the bar falls back to the default estimate.
    }
}

/** `{ ms, runs }`: the median of the last few successful runs, or the fallback with 0 runs. */
export function expected(key, fallbackMs) {
    const past = history()[key] ?? [];
    if (!past.length) return { ms: fallbackMs, runs: 0 };
    const sorted = [...past].sort((a, b) => a - b);
    return { ms: sorted[Math.floor(sorted.length / 2)], runs: past.length };
}

/**
 * Runs `call` as the activity `key`, so a TimedBar and the sidebar can show it.
 * `kind` names the timing history shared by every call of that sort, e.g. one key per
 * job but one "tailor" history. Resolves or rejects exactly as `call` does.
 */
export async function track(key, call, { kind, label, fallbackMs }) {
    const { ms, runs } = expected(kind, fallbackMs);
    const startedAt = Date.now();
    publish(key, { key, kind, label, status: "running", startedAt, finishedAt: null, expectedMs: ms, runs, error: null });
    // The call starts a step record on the server; the sidebar asks for it now, not at its next idle poll.
    announceSteps();
    try {
        const result = await call();
        const finishedAt = Date.now();
        remember(kind, finishedAt - startedAt);
        publish(key, { status: "done", finishedAt });
        return result;
    } catch (failure) {
        publish(key, { status: "failed", finishedAt: Date.now(), error: failure?.message ?? "Failed." });
        throw failure;
    } finally {
        announceSteps();
    }
}

function subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

/** Every tracked call, keyed by activity. */
export function useActivities() {
    return useSyncExternalStore(subscribe, () => activities, () => activities);
}

/** One tracked call, or undefined before its first run in this session. */
export function useActivity(key) {
    return useActivities()[key];
}

// ---------------------------------------------------------------------------------------
// Batch runs: a page that starts one says so, and the sidebar follows that run too.

export const RUN_STARTED = "jobpilot:run-started";

export function announceRun(kind) {
    window.dispatchEvent(new CustomEvent(RUN_STARTED, { detail: { kind } }));
}

// Step records: anything that starts or ends a step says so, and every poller reads again.

export const STEPS_CHANGED = "jobpilot:steps-changed";

export function announceSteps() {
    window.dispatchEvent(new CustomEvent(STEPS_CHANGED));
}
