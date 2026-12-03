"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Loader2, ScanText, Square } from "lucide-react";

import { useRun } from "@/hooks/useRun";
import { ApiError, countUnenriched, startRun, stopRun } from "@/services";
import { Panel } from "@/component/ui/panel";
import { Button } from "@/component/ui/button";
import { Tooltip } from "@/component/ui/tooltip";
import { toast } from "@/component/ui/toast";
import { cn } from "@/util/helper";

const WHAT = "Reads the posting with the local model and fills its tech stack, experience, salary, work mode and job type, so Search can filter on them. One model call per job, one job at a time. No match score — Analyze still does that, and reuses this read.";

/**
 * The processing run (`enrichment` on the AI tier): jobs whose posting the model has
 * not read yet, one at a time. `start()` takes every one until none is left or you stop
 * it; `process(jobIds)` takes just those, queued into your run if one is going.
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

/** The header button: Process every unread job, and Stop while a run is going. */
export function EnrichJobs({ enrichment }) {
    const { running, unread, stopping } = enrichment;

    if (running)
        return (
            <Button size="sm" variant="outline" onClick={enrichment.stop} disabled={stopping}>
                {stopping ? <Loader2 className="animate-spin" /> : <Square />}
                {stopping ? "Stopping…" : "Stop"}
            </Button>
        );

    return (
        <Tooltip align="end" content={WHAT}>
            <Button size="sm" onClick={enrichment.start} disabled={!unread}>
                <ScanText />
                {unread == null ? "Process all" : unread ? `Process all ${unread}` : "All jobs processed"}
            </Button>
        </Tooltip>
    );
}

/** Progress of the current or last run. */
export function EnrichmentProgress({ enrichment, className }) {
    const { run, running, stopping, error, watching, checkAgain } = enrichment;
    if (!run && !error) return null;

    const done = run?.results.length ?? 0;
    const total = Math.max(run?.total ?? 0, done);
    const failed = run?.results.filter(hadProblem).length ?? 0;

    let line = null;
    if (run && running)
        line = `${stopping ? "Stopping after this job — " : ""}Processed ${done} of ${total || "…"}${failed ? ` · ${failed} could not be read` : ""}`;
    else if (run?.status === "done" || run?.status === "stopped")
        line = `${run.status === "stopped" ? "Stopped" : "Done"} — ${done - failed} processed${failed ? `, ${failed} could not be read` : ""}.`;
    else if (run?.status === "failed") line = `Processing stopped after ${done}: ${run.error}`;

    return (
        <Panel className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-3 text-[13px]", className ?? "mt-4")}>
            {running ? <Loader2 className="size-[15px] animate-spin text-primary" /> : <ScanText className="size-[15px] text-primary" />}
            {line ? <span>{line}</span> : null}
            {error ? (
                <span className="inline-flex items-center gap-1.5 text-risk-ink">
                    <AlertTriangle className="size-[13px]" />
                    {error}
                    {running && !watching ? (
                        <button type="button" className="underline" onClick={checkAgain}>
                            Check again
                        </button>
                    ) : null}
                </span>
            ) : null}
        </Panel>
    );
}

export function hadProblem(result) {
    return Boolean(result.error) || Object.values(result.steps ?? {}).some((step) => !step.ok);
}
