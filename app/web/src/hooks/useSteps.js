"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { getActiveSteps, getJobSteps } from "@/services";
import { RUN_STARTED, STEPS_CHANGED, expected } from "@/lib/progress";

// A model step takes over a minute, so 3 s is invisible; idle, a run started in another
// tab or from Claude Code still shows within half a minute.
export const FAST_MS = 3000;
export const IDLE_MS = 30000;

/** A server time as milliseconds since the epoch, or null. */
export function msOf(iso) {
    const at = iso ? Date.parse(iso) : NaN;
    return Number.isNaN(at) ? null : at;
}

/**
 * Reads `read()` now, then again every FAST_MS while `busy(answer)` or `active`, else
 * every `idleMs` (null: not until something changes). A page that starts a run or a
 * step announces it, and every poller reads at once.
 */
function usePoll(read, busy, { key, active = false, idleMs = IDLE_MS }) {
    const [answer, setAnswer] = useState(null);
    const timer = useRef(null);
    // Each read gets a number; only the newest schedules the next, so reads never pile up.
    const latest = useRef(0);
    const mounted = useRef(true);
    const live = useRef({ read, busy, active, idleMs });
    live.current = { read, busy, active, idleMs };

    const poll = useCallback(async () => {
        const mine = ++latest.current;
        clearTimeout(timer.current);
        let next = null;
        try {
            next = await live.current.read();
        } catch {
            // Progress is a view of the records: a missed read keeps the last answer shown.
            next = undefined;
        }
        if (!mounted.current || mine !== latest.current) return;
        if (next !== undefined) setAnswer(next);
        const fast = live.current.active || (next != null && live.current.busy(next));
        const wait = fast ? FAST_MS : live.current.idleMs;
        if (wait != null) timer.current = setTimeout(poll, wait);
    }, []);

    useEffect(() => {
        mounted.current = true;
        poll();
        const again = () => poll();
        window.addEventListener(RUN_STARTED, again);
        window.addEventListener(STEPS_CHANGED, again);
        return () => {
            mounted.current = false;
            clearTimeout(timer.current);
            window.removeEventListener(RUN_STARTED, again);
            window.removeEventListener(STEPS_CHANGED, again);
        };
    }, [poll, key]);

    useEffect(() => {
        if (active) poll();
    }, [active, poll]);

    return [answer, poll];
}

const anyListed = (steps) => steps.length > 0;
const anyRunning = (steps) => Object.values(steps).some((step) => step?.state === "running");

/**
 * Your running and just-finished steps, from every tab and from Claude Code: the
 * sidebar's source. Null before the first answer.
 */
export function useActiveSteps() {
    const [steps] = usePoll(getActiveSteps, anyListed, { key: "active" });
    return steps;
}

/**
 * One job's steps — `{ process, match, tailor, interviewPrep }` — kept current while
 * any runs, or while `active` (a call this page started that has not answered yet).
 * Idle, it waits for an announcement rather than polling.
 */
export function useJobSteps(jobId, { active = false } = {}) {
    const read = useCallback(() => getJobSteps(jobId), [jobId]);
    const [steps, reload] = usePoll(read, anyRunning, { key: jobId, active, idleMs: null });
    return { steps, reload };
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
