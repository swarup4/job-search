"use client";

import { useCallback, useEffect, useState } from "react";
import { ScanText } from "lucide-react";

import { useRun } from "@/hooks/useRun";
import { ApiError, countUnenriched, startRun, stopRun } from "@/services";
import { BatchBar } from "@/component/Progress";
import { Button } from "@/component/ui/button";
import { Tooltip } from "@/component/ui/tooltip";
import { toast } from "@/component/ui/toast";

const WHAT = "Reads the posting with the local model and fills its tech stack, experience, salary, work mode and job type, so Search can filter on them. One model call per job, a few jobs side by side. No match score — Analyze still does that, and reuses this read.";

/**
 * The processing run (`enrichment` on the AI tier): jobs whose posting the model has
 * not read yet, `run.atOnce` side by side (processing.parallel_jobs in ai/config/config.py).
 * `start()` takes every one until none is left or you stop it; `process(jobIds)` takes
 * just those, queued into your run if one is going.
 *
 * `onEvent(event, { replay })` sees every event, so a page can mark rows as they go;
 * `onFinished` runs when a run this page watched ends.
 */
export function useEnrichment({ onEvent, onFinished } = {}) {
    const [unread, setUnread] = useState(null);
    const [stopping, setStopping] = useState(false);

    const recount = useCallback(async () => {
        try {
            setUnread(await countUnenriched());
        } catch {
            setUnread(null);
        }
    }, []);

    useEffect(() => {
        recount();
    }, [recount]);

    const run = useRun("enrichment", {
        onEvent: (event, meta) => {
            if (event.type === "job_done" && !meta.replay) recount();
            onEvent?.(event, meta);
        },
        onFinished: (event) => {
            setStopping(false);
            if (event.status === "failed") toast.error(event.error ?? "Processing stopped.");
            else
                toast.success(
                    `${event.status === "stopped" ? "Stopped" : "Done"}: ${event.enriched} job${event.enriched === 1 ? "" : "s"} processed` +
                        (event.failed ? `, ${event.failed} could not be read` : "") +
                        (event.remaining ? `, ${event.remaining} left.` : ".")
                );
            recount();
            onFinished?.(event);
        },
    });

    async function stop() {
        setStopping(true);
        try {
            await stopRun("enrichment");
        } catch (failure) {
            setStopping(false);
            toast.error(failure instanceof ApiError ? failure.message : "Could not stop the run.");
        }
    }

    /** Resolves to `{ error }` when the jobs could not be started or queued. */
    async function process(jobIds) {
        // Already following your run: queue into it, no need to reopen the stream.
        if (!run.running) return run.start({ jobIds });
        try {
            await startRun("enrichment", { jobIds });
            return {};
        } catch (failure) {
            return { error: failure instanceof ApiError ? failure.message : "Could not queue the job." };
        }
    }

    return { ...run, start: () => run.start(), process, unread, stopping, stop, recount };
}

/** The header button: Process every unread job. Hidden while a run is going: the progress bar has Stop. */
export function EnrichJobs({ enrichment }) {
    const { running, unread } = enrichment;

    if (running) return null;

    return (
        <Tooltip align="end" content={WHAT}>
            <Button size="sm" onClick={enrichment.start} disabled={!unread}>
                <ScanText />
                {unread == null ? "Process all" : unread ? `Process all ${unread}` : "All jobs processed"}
            </Button>
        </Tooltip>
    );
}

/** Progress of the current or last run: one segment per job, with time left. */
export function EnrichmentProgress({ enrichment, names, className }) {
    const { run, timeline, running, stopping, error, watching, checkAgain, stop } = enrichment;
    if (!run && !error) return null;

    const { items, states, durations, now } = batchOf(run, timeline, running, names);
    return (
        <BatchBar
            icon={ScanText}
            noun="jobs"
            title="Processing jobs"
            states={states}
            items={items}
            now={now}
            status={run?.status ?? "running"}
            startedAt={run?.startedAt ? Date.parse(run.startedAt) : null}
            finishedAt={run?.finishedAt ? Date.parse(run.finishedAt) : null}
            durations={durations}
            atOnce={run?.atOnce ?? 1}
            note={running ? `One local model call per job, ${run?.atOnce ?? 1} at a time.` : null}
            onStop={stop}
            stopping={stopping}
            error={error ?? (run?.status === "failed" ? run.error : null)}
            onCheckAgain={running && !watching ? checkAgain : null}
            className={className ?? "mt-4"}
        />
    );
}

/**
 * Each job in run order — finished, then those in hand, then the rest — with its
 * state, name and time, plus how long each finished one took. Shared by every run over
 * jobs. `names` (jobId → { title, company }) names jobs the run has not reached yet.
 */
export function batchOf(run, timeline = {}, running, names = {}) {
    const results = run?.results ?? [];
    const byId = Object.fromEntries(results.map((result) => [result.jobId, result]));
    const inHand = running ? Object.keys(timeline).filter((id) => timeline[id].startedAt && !timeline[id].finishedAt && !byId[id]) : [];
    const ids = [...new Set([...results.map((result) => result.jobId), ...inHand, ...(run?.jobIds ?? [])])];

    const items = ids.map((id) => {
        const result = byId[id];
        const timing = timeline[id];
        let state = "waiting";
        if (result) state = result.skipped ? "skipped" : hadProblem(result) ? "failed" : "done";
        else if (inHand.includes(id)) state = "running";
        return {
            id,
            state,
            title: result?.title || timing?.title || names[id]?.title || null,
            company: result?.company || timing?.company || names[id]?.company || null,
            startedAt: timing?.startedAt ?? null,
            finishedAt: timing?.finishedAt ?? null,
        };
    });
    const total = Math.max(run?.total ?? 0, items.length);
    const states = [...items.map((item) => item.state), ...Array(total - items.length).fill("waiting")];

    // A skipped job took no model call; counting it would make the estimate too short.
    const durations = items
        .filter((item) => item.state !== "skipped" && item.startedAt && item.finishedAt)
        .map((item) => item.finishedAt - item.startedAt);
    const current = items.filter((item) => inHand.includes(item.id)).map((item) => [item.title, item.company].filter(Boolean).join(" · "));
    return { items, states, durations, now: current.length ? current.join(" | ") : null };
}

export function hadProblem(result) {
    return Boolean(result.error) || Object.values(result.steps ?? {}).some((step) => !step.ok);
}
