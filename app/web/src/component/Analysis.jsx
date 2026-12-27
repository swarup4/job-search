"use client";

import { useEffect, useRef } from "react";
import { Loader2, Sparkles } from "lucide-react";

import { useRun } from "@/hooks/useRun";
import { msOf, useJobSteps } from "@/hooks/useSteps";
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
 * On opening the page it joins your run if one is going, so a refresh or a page change
 * does not lose it. A run that had already ended is not shown: its results are in the
 * database. A single job shows its steps in a StepTracker on the job page.
 */
export function useAnalysis(onFinished) {
    const single = useRef(false);
    const followed = useRef(false);

    const analysis = useRun("analysis", {
        onFinished: (event) => {
            if (event.status === "failed") toast.error(event.error ?? "The analysis stopped.");
            else if (!single.current) toast.success("Analysis run finished.");
            onFinished?.();
        },
        onEvent: (event, { replay }) => {
            if (event.type === "run_started") {
                single.current = event.run.jobIds.length === 1;
                followed.current = true;
            }
            // Another job was queued into the run, so its end is a batch's.
            if (event.type === "queued") single.current = false;
            if (replay && event.type === "run_done") analysis.reset();
            if (replay) return;
            switch (event.type) {
                case "job_done":
                    if (event.error) toast.error(`${event.title || "Job"}: ${event.error}`);
                    else if (event.score != null) toast.success(`${event.title}: ${event.score}% match.`);
                    else if (single.current) toast.info(`${event.title || "Job"}: analysis finished.`);
                    break;
                default:
                    break;
            }
        },
    });

    useEffect(() => {
        analysis.join().then((outcome) => {
            // The AI tier being down is not this page's news unless it was following a run.
            if (outcome === "none" || (outcome === "lost" && !followed.current)) analysis.reset();
            // It ended, and was deleted, while the connection was down.
            if (outcome === "none" && followed.current) onFinished?.();
        });
        // Once: these only use refs and setters, so the first render's are good.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    return analysis;
}

/** Where one job stands in the run: "queued", "running", or null when the run is not waiting on it. */
export function placeInRun({ run, running, timeline }, jobId) {
    if (!running) return null;
    // Counted, since a job that failed can be queued again.
    const asked = run.jobIds.filter((id) => id === jobId).length;
    const answered = run.results.filter((result) => result.jobId === jobId).length;
    if (asked <= answered) return null;
    const { startedAt = 0, finishedAt = 0 } = timeline[jobId] ?? {};
    return startedAt > finishedAt ? "running" : "queued";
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
            atOnce={run?.atOnce ?? 1}
            note={running ? "Two model calls per job: tech stack, then match." : null}
            error={error ?? (run?.status === "failed" ? run.error : null)}
            onCheckAgain={running && !watching ? checkAgain : null}
            className="mt-5"
        />
    );
}

// Every AI step a job goes through, in order, as the server records them.
const JOB_STEPS = [
    { key: "process", label: "Process", what: "Reads the posting: tech stack, experience, salary, work mode and job type", model: true },
    { key: "match", label: "Match", what: "Compares each requirement with your resume", model: true },
    { key: "tailor", label: "Resume tailor", what: "Writes a resume for this job from your profile", model: true },
    { key: "interviewPrep", label: "Interview prep", what: "Likely questions, and stories from your profile", model: true },
];

/**
 * The job's steps from their records on the server, so a reload, a dropped stream or a
 * run started in another tab shows the same state. `active` shows the tracker while a
 * call this page made is still going; `onSettled` runs when a step this page saw running ends.
 */
export function JobSteps({ jobId, active = false, onSettled }) {
    const { steps } = useJobSteps(jobId);
    const seenRunning = useRef(new Set());

    useEffect(() => {
        if (!steps) return;
        const running = new Set(JOB_STEPS.map((s) => s.key).filter((key) => steps[key]?.state === "running"));
        const ended = [...seenRunning.current].some((key) => !running.has(key));
        seenRunning.current = running;
        if (ended) onSettled?.();
    }, [steps, onSettled]);

    if (!steps) return null;
    const rows = JOB_STEPS.map((step) => {
        const record = steps[step.key] ?? { state: "waiting" };
        const startedAt = msOf(record.startedAt);
        const finishedAt = msOf(record.finishedAt);
        return {
            ...step,
            state: record.state === "skipped" ? "done" : record.state,
            ms: startedAt && finishedAt ? finishedAt - startedAt : null,
            startedAt: record.state === "running" ? startedAt : null,
            error: record.state === "failed" ? record.error : null,
        };
    });
    if (!active && rows.every((row) => row.state === "waiting")) return null;

    const running = rows.some((row) => row.state === "running");
    const failed = rows.some((row) => row.state === "failed");
    return (
        <StepTracker
            title={running ? "Working on this job" : failed ? "A step did not finish" : "This job's steps"}
            steps={rows}
            startedAt={null}
            finishedAt={null}
            running={running}
            footer="Runs on your local model. Each model step takes about a minute on this machine."
            className="mt-4"
        />
    );
}
