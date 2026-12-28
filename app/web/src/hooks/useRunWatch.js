"use client";

import { useEffect, useState } from "react";

import { RETRY_DELAYS_MS } from "@/hooks/useRun";
import { followRun } from "@/services";
import { RUN_STARTED, stampOf } from "@/lib/progress";

const ITEM_DONE = new Set(["job_done", "company_done"]);

/**
 * A read-only follower of your latest `kind` run, for the sidebar: it never starts a
 * run, and keeps following while pages change. Reopens when a page announces a new run.
 * `{ status, done, failed, total, startedAt, finishedAt, durations, now, working }`, or null when
 * you have no run of this kind.
 */
export function useRunWatch(kind) {
    const [snapshot, setSnapshot] = useState(null);

    useEffect(() => {
        let controller = null;

        async function follow(attempt = 0) {
            controller?.abort();
            const mine = new AbortController();
            controller = mine;
            let state = null;
            let lastAt = null;
            let inHand = null;
            let retry = attempt;
            const push = () => setSnapshot(state && { ...state, durations: [...state.durations] });
            try {
                const outcome = await followRun(kind, {
                    signal: mine.signal,
                    onEvent: (event) => {
                        retry = 0;
                        const at = stampOf(event);
                        if (event.type === "run_started") {
                            const run = event.run;
                            state = {
                                status: run.status,
                                done: 0,
                                failed: 0,
                                total: run.total || run.jobIds?.length || run.companies || 0,
                                startedAt: Date.parse(run.startedAt),
                                finishedAt: null,
                                durations: [],
                                now: null,
                                working: false,
                            };
                            lastAt = state.startedAt;
                        } else if (!state) {
                            return;
                        } else if (event.type === "progress" || event.type === "queued") {
                            state.total = event.total;
                        } else if (event.type === "search_started") {
                            state.total = event.companies;
                        } else if (event.type === "job_started") {
                            inHand = { title: event.title, at };
                            state.now = event.title;
                            state.working = true;
                        } else if (ITEM_DONE.has(event.type)) {
                            state.done += 1;
                            if (event.error || Object.values(event.steps ?? {}).some((step) => !step.ok)) state.failed += 1;
                            // Jobs have a start event; companies only finish, so time from the last finish.
                            if (!event.skipped) state.durations.push(at - (inHand?.at ?? lastAt));
                            lastAt = at;
                            inHand = null;
                            state.working = false;
                            state.now = event.type === "company_done" ? event.name : null;
                            state.total = Math.max(state.total, state.done);
                        } else if (event.type === "run_done") {
                            state.status = event.status;
                            state.finishedAt = event.finishedAt ? Date.parse(event.finishedAt) : at;
                        }
                        push();
                    },
                });
                if (outcome?.none) {
                    if (!mine.signal.aborted) setSnapshot(null);
                    return;
                }
            } catch {
                // Dropped or unreachable: tried again below, like a stream that just closed.
            }
            if (mine.signal.aborted || state?.finishedAt) return;
            if (retry < RETRY_DELAYS_MS.length) {
                await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS_MS[retry]));
                if (!mine.signal.aborted) follow(retry + 1);
                return;
            }
            // Nothing is known about the run any more, and its clock would keep counting.
            setSnapshot(null);
        }

        const onStarted = (event) => {
            if (event.detail?.kind === kind) follow();
        };
        follow();
        window.addEventListener(RUN_STARTED, onStarted);
        return () => {
            window.removeEventListener(RUN_STARTED, onStarted);
            controller?.abort();
        };
    }, [kind]);

    return snapshot;
}
