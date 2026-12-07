"use client";

import { useRef } from "react";
import { Loader2, Sparkles } from "lucide-react";

import { useRun } from "@/hooks/useRun";
import { BatchBar, StepTracker } from "@/component/Progress";
import { batchOf } from "@/component/Enrichment";
import { Button } from "@/component/ui/button";
import { Tooltip } from "@/component/ui/tooltip";
import { toast } from "@/component/ui/toast";

/** How many unscored jobs one "Analyze new jobs" click takes. */
export const BATCH = 10;

const PER_JOB = "About a minute and ~$0.001 per job.";

// In the order the AI tier runs them (agents/analysis.py).
const STEPS = [
    { key: "techStack", label: "Tech stack", what: "Reads the posting and pulls out the technologies", model: true },
    { key: "details", label: "Details", what: "Experience, salary, work mode and job type from that read", model: false },
    { key: "match", label: "Match", what: "Compares each requirement with your resume", model: true },
];

/**
 * An Analyze run — a single job, or the newest few unscored — followed until it ends,
 * when `onFinished` reloads the page's data from the database.
 *
 * Nothing is asked on page load: results live in the database. A single job shows its
 * steps in a StepTracker on the job page; a batch announces each job as a toast.
 */
export function useAnalysis(onFinished) {
    const single = useRef(false);

    const analysis = useRun("analysis", {
        onFinished: (event) => {
            if (event.status === "failed") toast.error(event.error ?? "The analysis stopped.");
            else if (!single.current) toast.success("Analysis run finished.");
            onFinished?.();
        },
        onEvent: (event, { replay }) => {
            if (replay) return;
            const one = single.current;
            switch (event.type) {
                case "job_done":
                    if (event.error) toast.error(`${event.title || "Job"}: ${event.error}`);
                    else if (event.score != null)
                        toast.success(
                            one ? `Analysis finished — ${event.score}% match.` : `${event.title}: ${event.score}% match.`
                        );
                    else if (one) toast.info("Analysis finished.");
                    break;
                default:
                    break;
            }
        },
    });

    async function start(body) {
        single.current = (body.jobIds?.length ?? 0) === 1;
        await analysis.start(body);
    }

    return { ...analysis, start };
}

/** The header button: analyze the newest jobs you have not scored yet. */
export function AnalyzeNewJobs({ analysis, unscored }) {
    const take = Math.min(BATCH, unscored);
    return (
        <Tooltip
            align="end"
            content={`Renders, embeds, reads experience / salary / work mode / job type, and scores the newest ${take || BATCH} jobs you have not scored yet. ${PER_JOB}`}
        >
            <Button
                size="sm"
                onClick={() => analysis.start({ newest: take })}
                disabled={analysis.running || !take}
            >
                {analysis.running ? <Loader2 className="animate-spin" /> : <Sparkles />}
                {analysis.running ? "Analyzing…" : take ? `Analyze ${take} new jobs` : "No new jobs"}
            </Button>
        </Tooltip>
    );
}

/** Progress of the current or last batch, under the stat cards. */
export function AnalysisProgress({ analysis, names }) {
    const { run, timeline, running, error, watching, checkAgain } = analysis;
    if (!run && !error) return null;

    const { items, states, durations, now } = batchOf(run, timeline, running, names);
    const step = Object.values(timeline).find((job) => job.startedAt && !job.finishedAt)?.step;
    const label = STEPS.find((s) => s.key === step)?.label;
    return (
        <BatchBar
            icon={Sparkles}
            noun="jobs"
            title="Match & score"
            states={states}
            items={items}
            now={now ? `${now}${label ? ` — ${label}` : ""}` : null}
            status={run?.status ?? "running"}
            startedAt={run?.startedAt ? Date.parse(run.startedAt) : null}
            finishedAt={run?.finishedAt ? Date.parse(run.finishedAt) : null}
            durations={durations}
            note={running ? "Two model calls per job: tech stack, then match." : null}
            error={error ?? (run?.status === "failed" ? run.error : null)}
            onCheckAgain={running && !watching ? checkAgain : null}
            className="mt-5"
        />
    );
}

/** One job's analysis, step by step, on its own page. Null unless a run covers this job. */
export function AnalysisSteps({ analysis, jobId }) {
    const { run, timeline, running } = analysis;
    if (!run?.jobIds?.includes(jobId)) return null;
    const job = timeline[jobId];
    if (!job && !running) return null;

    const steps = STEPS.map((step) => {
        const at = job?.steps?.[step.key];
        let state = "waiting";
        if (at?.finishedAt) state = at.ok === false ? "failed" : "done";
        else if (at?.startedAt) state = "running";
        return {
            ...step,
            state,
            ms: at?.finishedAt && at?.startedAt ? at.finishedAt - at.startedAt : null,
            startedAt: state === "running" ? at.startedAt : null,
        };
    });
    const waitingTurn = running && !job;
    return (
        <StepTracker
            title={waitingTurn ? "Waiting for the analysis ahead of this one…" : job?.finishedAt ? "Analysis finished" : "Analyzing this job"}
            steps={steps}
            startedAt={job?.startedAt ?? null}
            finishedAt={job?.finishedAt ?? null}
            running={running && !job?.finishedAt}
            footer="Runs on your local model. Each model step takes about a minute on this machine."
            className="mt-4"
        />
    );
}
