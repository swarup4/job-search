"use client";

import { useEffect, useRef, useState } from "react";

import { ApiError, followRun, startRun } from "@/services";
import { announceRun, stampOf } from "@/lib/progress";

// Events that are one finished item of the run, collected into `run.results`.
const RESULT_EVENTS = new Set(["job_done", "company_done"]);
// A stream can close mid-run (a proxy, sleep, a network blip) while the run goes on, so
// reconnect after the last event before saying progress was lost.
export const RETRY_DELAYS_MS = [1000, 2000, 4000, 8000, 15000];

/**
 * One background run on the AI tier — `discovery`, `analysis`, `scoring` or `followup` — started or
 * joined, and followed over its event stream until `run_done`.
 *
 * The stream replays from `run_started`, which carries the run, and marks what had
 * already happened as `replay`. A page that joins (a start that answers a run already
 * going) shows replayed events without announcing them; one that started the run
 * announces everything.
 *
 * `onEvent(event, { replay })` sees every event; `onFinished` runs once, when the run
 * ends while this page is watching.
 *
 * `join()` follows the latest run without starting one, for a page opened mid-run;
 * `pause()` closes the stream and keeps what is shown, until the next `join()`.
 */
export function useRun(kind, { onEvent, onFinished } = {}) {
    const [run, setRun] = useState(null);
    // jobId → { title, startedAt, finishedAt, step, steps: { name: { startedAt, finishedAt, ok } } }
    const [timeline, setTimeline] = useState({});
    const [error, setError] = useState(null);
    const [watching, setWatching] = useState(true);
    // Refs, not state: the stream's handlers outlive the render that created them.
    const handlers = useRef({ onEvent, onFinished });
    handlers.current = { onEvent, onFinished };
    const stream = useRef(null);
    const lastId = useRef(null);
    const ended = useRef(false);
    const joining = useRef(false);

    useEffect(() => () => stream.current?.abort(), []);

    function time(event) {
        const at = stampOf(event);
        const id = event.jobId;
        const entry = (current) => current[id] ?? { steps: {} };
        if (event.type === "run_started") setTimeline({});
        else if (event.type === "job_started")
            setTimeline((current) => ({ ...current, [id]: { ...entry(current), title: event.title, company: event.company, startedAt: at } }));
        else if (event.type === "step_started")
            setTimeline((current) => {
                const job = entry(current);
                return { ...current, [id]: { ...job, step: event.step, steps: { ...job.steps, [event.step]: { startedAt: at } } } };
            });
        else if (event.type === "step")
            setTimeline((current) => {
                const job = entry(current);
                const step = { ...job.steps[event.step], finishedAt: at, ok: event.ok };
                return { ...current, [id]: { ...job, steps: { ...job.steps, [event.step]: step } } };
            });
        else if (event.type === "job_done")
            setTimeline((current) => ({ ...current, [id]: { ...entry(current), step: null, finishedAt: at } }));
    }

    function apply(event) {
        const replay = joining.current && event.replay;
        time(event);
        if (event.type === "run_started") setRun(event.run);
        else if (event.type === "progress" || event.type === "queued")
            setRun((prev) =>
                prev ? { ...prev, total: event.total, jobIds: [...(prev.jobIds ?? []), ...(event.jobIds ?? [])] } : prev
            );
        else if (RESULT_EVENTS.has(event.type)) {
            setRun((prev) =>
                prev
                    ? {
                          ...prev,
                          results: [...prev.results, event],
                          ...(event.scored != null ? { scored: event.scored, failed: event.failed } : {}),
                      }
                    : prev
            );
        } else if (event.type === "search_started") {
            setRun((prev) => (prev ? { ...prev, companies: event.companies, searches: event.searches } : prev));
        } else if (event.type === "open_search") {
            const { companies, openCompanies, directory } = event;
            setRun((prev) => (prev ? { ...prev, companies, openCompanies, directory } : prev));
        } else if (event.type === "run_done") {
            ended.current = true;
            setRun((prev) =>
                prev
                    ? {
                          ...prev,
                          status: event.status,
                          error: event.error,
                          finishedAt: event.finishedAt,
                          ...(event.stopReason ? { stopReason: event.stopReason } : {}),
                      }
                    : prev
            );
        }
        handlers.current.onEvent?.(event, { replay });
        if (event.type === "run_done" && !replay) handlers.current.onFinished?.(event);
    }

    /** Resolves when the stream ends for good: "none" with no run, "lost" when it cannot be reached. */
    async function follow({ join = false, resume = false, quiet = false, attempt = 0 } = {}) {
        stream.current?.abort();
        const controller = new AbortController();
        stream.current = controller;
        if (!resume) {
            joining.current = join;
            lastId.current = null;
            ended.current = false;
        }
        setWatching(true);
        let retry = attempt;
        let failure = "Lost the run's progress.";
        try {
            const outcome = await followRun(kind, {
                onEvent: (event, id) => {
                    lastId.current = id;
                    retry = 0;
                    apply(event);
                },
                lastEventId: lastId.current,
                signal: controller.signal,
            });
            if (controller.signal.aborted) return;
            // 204: the run is gone — it ended while the connection was down, and was deleted.
            if (outcome?.none) {
                if (quiet) return "none";
                setRun(null);
                setError("This run has ended. Reload the page to see its results.");
                return;
            }
            if (ended.current) return;
        } catch (thrown) {
            if (controller.signal.aborted) return;
            if (thrown instanceof ApiError) failure = thrown.message;
        }
        if (retry < RETRY_DELAYS_MS.length) {
            await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS_MS[retry]));
            if (controller.signal.aborted) return;
            return follow({ resume: true, quiet, attempt: retry + 1 });
        }
        setError(failure);
        setWatching(false);
        return "lost";
    }

    /** Start a run — or join yours when one is already going. Resolves to `{ run }`, or
     * `{ error }` when it could not start (also kept in `error` for the page to show). */
    async function start(body) {
        setError(null);
        try {
            const started = await startRun(kind, body);
            setRun(started);
            announceRun(kind);
            // Progress already made means this run was going before the click.
            follow({ join: (started.results?.length ?? 0) > 0 });
            return { run: started };
        } catch (failure) {
            const message = failure instanceof ApiError ? failure.message : "Could not start the run.";
            setError(message);
            return { error: message };
        }
    }

    function checkAgain() {
        setError(null);
        follow({ resume: true });
    }

    const join = () => follow({ join: true, quiet: true });

    const pause = () => stream.current?.abort();

    function reset() {
        setRun(null);
        setTimeline({});
        setError(null);
    }

    const running = run?.status === "running";
    return { run, timeline, running, error, setError, watching, start, checkAgain, join, pause, reset };
}

/** Re-renders once a second while `active`, so an elapsed time keeps counting. */
export function useNow(active) {
    const [now, setNow] = useState(() => Date.now());
    useEffect(() => {
        if (!active) return undefined;
        setNow(Date.now());
        const timer = setInterval(() => setNow(Date.now()), 1000);
        return () => clearInterval(timer);
    }, [active]);
    return now;
}
