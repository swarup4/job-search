"use client";

import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useDispatch, useSelector, useStore } from "react-redux";
import { ScanText } from "lucide-react";

import { useRun } from "@/hooks/useRun";
import { ApiError, startRun, stopRun } from "@/services";
import { BatchBar } from "@/component/Progress";
import { Button } from "@/component/ui/button";
import { Tooltip } from "@/component/ui/tooltip";
import { toast } from "@/component/ui/toast";
import { processingChanged, processingCleared } from "@/store/processing/processingSlice";

const WHAT = "Reads the posting with the local model and fills its tech stack, experience, salary, work mode and job type, so Search can filter on them. One model call per job, a few jobs side by side. No match score — Analyze still does that, and reuses this read.";

// A joined stream replays the run from its start and never says where the past ends: this
// long without an event means it has caught up.
const CAUGHT_UP_MS = 150;

const EnrichmentActions = createContext(null);

/**
 * Follows the processing run (`enrichment` on the AI tier) for the whole app and keeps it in
 * Redux, so it stays on screen while pages change. Mounted once, by AppShell.
 *
 * On opening the app or coming back to the tab it joins the run kept in Redis, and holds the
 * screen as it was until the replay has caught up. A run that ended before the app was
 * opened is not shown.
 */
export function EnrichmentProvider({ children }) {
    const store = useStore();
    const dispatch = useDispatch();
    const [stopping, setStopping] = useState(false);
    const [held, setHeld] = useState(true);
    // Also a ref: events can arrive before the render that holds.
    const holding = useRef(true);
    const caughtUp = useRef(null);
    const followedId = useRef(null);
    const shown = () => store.getState().processing.run;

    const { run, timeline, error, watching, ...follower } = useRun("enrichment", {
        onEvent: (event, { replay }) => {
            if (event.type === "run_started") followedId.current = event.run.id;
            if (event.type === "run_done") ended(event, replay);
            else if (holding.current) {
                clearTimeout(caughtUp.current);
                caughtUp.current = setTimeout(release, CAUGHT_UP_MS);
            }
        },
    });

    function hold() {
        holding.current = true;
        setHeld(true);
    }

    function release() {
        clearTimeout(caughtUp.current);
        holding.current = false;
        setHeld(false);
    }

    function ended(event, replay) {
        const before = shown();
        const wasShown = before?.id === followedId.current;
        setStopping(false);
        if (replay && !wasShown) {
            clearTimeout(caughtUp.current);
            follower.reset();
            return;
        }
        release();
        if (!wasShown || before.status === "running") announceEnd(event);
    }

    async function join() {
        hold();
        const outcome = await follower.join();
        if (outcome === "none") {
            // A finished run is deleted a minute after it ends, so its totals are gone.
            if (shown()?.status === "running") toast.info("Processing ended while you were away.");
            follower.reset();
            release();
        }
        // Unreachable: worth saying only about a run that is on screen.
        if (outcome === "lost" && shown()?.status === "running") release();
    }

    // Before paint, so a row never flashes back to idle between a click and its run.
    useLayoutEffect(() => {
        if (!held) dispatch(processingChanged({ run, timeline, error, watching }));
    }, [held, run, timeline, error, watching, dispatch]);

    useEffect(() => {
        // Hidden tabs let go of the stream: browsers allow about six connections per host.
        const onVisibility = () => (document.hidden ? follower.pause() : join());
        join();
        document.addEventListener("visibilitychange", onVisibility);
        return () => {
            document.removeEventListener("visibilitychange", onVisibility);
            clearTimeout(caughtUp.current);
            dispatch(processingCleared());
        };
        // Once: these only use refs, setters and the store, so the first render's are good.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    async function start(body) {
        const outcome = await follower.start(body);
        release();
        return outcome;
    }

    /** Resolves to `{ error }` when the jobs could not be started or queued. */
    async function process(jobIds) {
        const current = shown();
        if (current?.status !== "running") return start({ jobIds });
        try {
            // Already following your run: queue into it, no need to reopen the stream.
            const queuedInto = await startRun("enrichment", { jobIds });
            // It ended as you clicked, so this is a new run.
            if (queuedInto.id !== current.id) join();
            return {};
        } catch (failure) {
            return { error: failure instanceof ApiError ? failure.message : "Could not queue the job." };
        }
    }

    async function stop() {
        setStopping(true);
        try {
            await stopRun("enrichment");
        } catch (failure) {
            setStopping(false);
            toast.error(failure instanceof ApiError ? failure.message : "Could not stop the run.");
        }
    }

    const actions = { start: () => start(), process, stop, stopping, checkAgain: follower.checkAgain };
    return <EnrichmentActions value={actions}>{children}</EnrichmentActions>;
}

function announceEnd(event) {
    if (event.status === "failed") toast.error(event.error ?? "Processing stopped.");
    else
        toast.success(
            `${event.status === "stopped" ? "Stopped" : "Done"}: ${event.enriched} job${event.enriched === 1 ? "" : "s"} processed` +
                (event.failed ? `, ${event.failed} could not be read` : "") +
                (event.remaining ? `, ${event.remaining} left.` : ".")
        );
}

/**
 * The processing run: jobs whose posting the model has not read yet, `run.atOnce` side by
 * side (processing.parallel_jobs in ai/config/config.py). `start()` takes every one until
 * none is left or you stop it; `process(jobIds)` takes just those, queued into your run if
 * one is going. `onFinished` runs when the run ends while the page is open.
 */
export function useEnrichment({ onFinished } = {}) {
    const processing = useSelector((state) => state.processing);
    // Kept current by the sidebar, which reads the status again as each job finishes.
    const unread = useSelector(({ status }) => (status.syncedAt ? status.badges.unprocessed : null));
    const running = processing.run?.status === "running";

    const wasRunning = useRef(running);
    useEffect(() => {
        if (wasRunning.current && !running) onFinished?.();
        wasRunning.current = running;
    }, [running, onFinished]);

    return { ...processing, ...useContext(EnrichmentActions), running, unread };
}

/** The header button: Process every unread job. Hidden while a run is going: the progress bar has Stop. */
export function EnrichJobs({ enrichment }) {
    const { running, unread } = enrichment;

    if (running) return null;

    // Said here too: Search has no progress panel to show it in.
    async function processAll() {
        const { error } = await enrichment.start();
        if (error) toast.error(error);
    }

    return (
        <Tooltip align="end" content={WHAT}>
            <Button size="sm" onClick={processAll} disabled={!unread}>
                <ScanText />
                {unread == null ? "Process all" : unread ? `Process all ${unread}` : "All jobs processed"}
            </Button>
        </Tooltip>
    );
}

/** Progress of the run: one segment per job, with time left. Gone once it is done or stopped; a failed run stays, with its reason. */
export function EnrichmentProgress({ enrichment, names, className }) {
    const { run, timeline, running, stopping, error, watching, checkAgain, stop } = enrichment;
    if (!error && (!run || ["done", "stopped"].includes(run.status))) return null;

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
