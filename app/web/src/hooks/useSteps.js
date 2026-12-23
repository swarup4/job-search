"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { followActiveSteps, getActiveSteps, getJobSteps } from "@/services";
import { expected } from "@/lib/progress";
import { RETRY_DELAYS_MS } from "@/hooks/useRun";

/** A server time as milliseconds since the epoch, or null. */
export function msOf(iso) {
    const at = iso ? Date.parse(iso) : NaN;
    return Number.isNaN(at) ? null : at;
}

// One stream per tab, shared by everything that shows steps: open while anything
// subscribes and the tab is visible, since browsers allow about six connections per host.
// `pushed` is a new object on every message, so a subscriber sees a change even when the
// list itself is the same.
let pushed = null;
let connection = null;
const listeners = new Set();

async function connect() {
    if (connection || document.hidden) return;
    const mine = new AbortController();
    connection = mine;
    let attempt = 0;
    while (!mine.signal.aborted) {
        try {
            await followActiveSteps({
                signal: mine.signal,
                onSteps: (steps) => {
                    if (mine.signal.aborted) return;
                    attempt = 0;
                    pushed = { steps };
                    for (const listener of listeners) listener();
                },
            });
        } catch (failure) {
            // A plain call renews the token, or goes to the login page when the session is over.
            if (failure?.status === 401 && !mine.signal.aborted) await getActiveSteps().catch(() => {});
        }
        if (mine.signal.aborted) return;
        const wait = RETRY_DELAYS_MS[Math.min(attempt++, RETRY_DELAYS_MS.length - 1)];
        await new Promise((resolve) => setTimeout(resolve, wait));
    }
}

function disconnect() {
    connection?.abort();
    connection = null;
}

const followVisibility = () => (document.hidden ? disconnect() : connect());

function subscribe(listener) {
    listeners.add(listener);
    if (listeners.size === 1) {
        document.addEventListener("visibilitychange", followVisibility);
        connect();
    }
    return () => {
        listeners.delete(listener);
        if (listeners.size) return;
        document.removeEventListener("visibilitychange", followVisibility);
        disconnect();
        pushed = null;
    };
}

/**
 * The latest push, `{ steps }`: a new object each time any step starts or ends, and on
 * every reconnect. Use it as an effect dependency to re-read a record once per change.
 */
export function useStepPush() {
    return useSyncExternalStore(subscribe, () => pushed, () => null);
}

/**
 * Your running and just-finished steps, from every tab and from Claude Code: the
 * sidebar's source. Null before the first answer.
 */
export function useActiveSteps() {
    return useStepPush()?.steps ?? null;
}

/** One job's steps — `{ process, match, tailor, interviewPrep }` — read again on each push. */
export function useJobSteps(jobId) {
    const push = useStepPush();
    const [steps, setSteps] = useState(null);

    useEffect(() => {
        let stale = false;
        getJobSteps(jobId)
            .then((next) => {
                if (!stale) setSteps(next);
            })
            // Progress is a view of the records: a missed read keeps the last answer shown.
            .catch(() => {});
        return () => {
            stale = true;
        };
    }, [jobId, push]);

    return { steps };
}

/**
 * A step record as the `activity` a TimedBar or a sidebar row draws: time against how
 * long the last few runs of `kind` took. Null for a step that never ran.
 */
export function activityOf(step, { kind, label, fallbackMs }) {
    if (!step || step.state === "waiting" || step.state === "skipped") return null;
    const { ms, runs } = expected(kind, fallbackMs);
    return {
        key: kind,
        kind,
        label,
        status: step.state,
        startedAt: msOf(step.startedAt),
        finishedAt: msOf(step.finishedAt),
        expectedMs: ms,
        runs,
        error: step.error,
    };
}
