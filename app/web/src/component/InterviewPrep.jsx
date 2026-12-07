"use client";

import { useEffect, useRef, useState } from "react";
import { MessagesSquare, RefreshCw, Sparkles } from "lucide-react";

import { ApiError, buildInterviewPrep, getInterviewPrep } from "@/services";
import { Button } from "@/component/ui/button";
import { Panel, PanelBody, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { toast } from "@/component/ui/toast";
import { TimedBar } from "@/component/Progress";
import { track, useActivity } from "@/lib/progress";
import { activityOf, useJobSteps } from "@/hooks/useSteps";

const TIMING = { kind: "interview", label: "Interview prep", fallbackMs: 60_000 };

/** The application stages a pack is offered at: once an employer has engaged. */
export const PREP_STAGES = new Set(["screening", "interview", "offer"]);

/**
 * Interview prep for one job: likely questions, a STAR outline for each requirement your
 * profile shows (with the line it rests on), and an honest answer for each gap. Built by
 * one model call on request, then stored, so reopening the page costs nothing.
 */
export function InterviewPrep({ jobId }) {
    const [pack, setPack] = useState(undefined);
    const [error, setError] = useState(null);
    const [building, setBuilding] = useState(false);
    // The step's record outlives this page: a build started before a reload, or in
    // another tab, still shows its bar.
    const { steps } = useJobSteps(jobId, { active: building });
    const record = steps?.interviewPrep;
    const local = useActivity(`interview:${jobId}`);
    const activity = record?.state === "running" ? activityOf(record, TIMING) : local;
    const inFlight = building || activity?.status === "running";

    function load() {
        getInterviewPrep(jobId)
            .then(setPack)
            .catch((failure) => {
                if (failure instanceof ApiError && failure.status === 404) setPack(null);
                else setError(failure instanceof ApiError ? failure.message : "Could not load your prep.");
            });
    }

    useEffect(load, [jobId]);

    // A build this page did not start has finished: show its pack.
    const wasRunning = useRef(false);
    useEffect(() => {
        const running = record?.state === "running";
        if (wasRunning.current && !running && !building) load();
        wasRunning.current = running;
    }, [record?.state, building]);

    async function build() {
        setBuilding(true);
        try {
            setPack(
                await track(`interview:${jobId}`, () => buildInterviewPrep(jobId), TIMING)
            );
            toast.success("Interview prep ready.");
        } catch (failure) {
            toast.error(failure instanceof ApiError ? failure.message : "Could not build the prep.");
        } finally {
            setBuilding(false);
        }
    }

    return (
        <Panel>
            <PanelHeader>
                <MessagesSquare className="size-[16px] text-primary" />
                <PanelTitle>Interview prep</PanelTitle>
                <span className="grow" />
                {pack ? (
                    <Button size="sm" variant="ghost" onClick={build} disabled={building}>
                        <RefreshCw className={building ? "animate-spin" : undefined} />
                        {building ? "Rebuilding…" : "Rebuild"}
                    </Button>
                ) : null}
            </PanelHeader>
            <PanelBody className="flex flex-col gap-5">
                {inFlight ? <TimedBar activity={activity} doing="Preparing" done="Prep ready" /> : null}
                {error ? <p className="text-[12.5px] text-risk-ink">{error}</p> : null}
                {pack === undefined && !error ? (
                    <p className="text-[13px] text-muted-foreground">Loading…</p>
                ) : null}
                {pack === null ? (
                    <div className="flex flex-col items-start gap-3">
                        <p className="text-[13.5px] leading-relaxed text-muted-foreground">
                            Likely questions, a STAR outline for each requirement your profile shows, and an honest
                            answer for each gap. Every story cites the line of your profile it rests on. One model
                            call, about a minute on a local model.
                        </p>
                        <Button onClick={build} disabled={building}>
                            <Sparkles />
                            {building ? "Preparing…" : "Prepare"}
                        </Button>
                    </div>
                ) : null}
                {pack ? <Pack pack={pack} /> : null}
            </PanelBody>
        </Panel>
    );
}

function Pack({ pack }) {
    return (
        <>
            {pack.questions.length ? (
                <section>
                    <h3 className="mb-2.5 text-[13px] font-medium">Likely questions</h3>
                    <ol className="list-decimal space-y-1.5 pl-5 text-[13.5px] leading-relaxed">
                        {pack.questions.map((question) => (
                            <li key={question}>{question}</li>
                        ))}
                    </ol>
                </section>
            ) : null}

            <section>
                <h3 className="mb-2.5 text-[13px] font-medium">
                    Your stories
                    <span className="ml-2 text-muted-foreground">{pack.stories.length}</span>
                </h3>
                {pack.stories.length ? (
                    <div className="flex flex-col gap-3">
                        {pack.stories.map((story) => (
                            <div key={story.requirement} className="rounded-sm border border-border p-4">
                                <p className="text-[13.5px] font-medium">{story.requirement}</p>
                                <dl className="mt-2 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px] leading-relaxed">
                                    <dt className="text-muted-foreground">Situation</dt>
                                    <dd>{story.situation}</dd>
                                    <dt className="text-muted-foreground">Action</dt>
                                    <dd>{story.action}</dd>
                                    <dt className="text-muted-foreground">Result</dt>
                                    <dd>{story.result}</dd>
                                </dl>
                                <p className="mt-3 border-t border-border pt-2.5 text-[12px] text-muted-foreground">
                                    From your profile: “{story.evidence}”
                                </p>
                            </div>
                        ))}
                    </div>
                ) : (
                    <p className="text-[12.5px] text-muted-foreground">
                        None that rest on a line of your profile.
                    </p>
                )}
            </section>

            {pack.gaps.length ? (
                <section>
                    <h3 className="mb-2.5 text-[13px] font-medium">If they ask about a gap</h3>
                    <div className="flex flex-col gap-2.5">
                        {pack.gaps.map((gap) => (
                            <div key={gap.requirement} className="text-[13px] leading-relaxed">
                                <span className="font-medium">{gap.requirement}: </span>
                                {gap.answer}
                            </div>
                        ))}
                    </div>
                </section>
            ) : null}

            <p className="text-[11.5px] text-muted-foreground">
                Built {new Date(pack.builtAt).toLocaleDateString(undefined, { dateStyle: "medium" })} · {pack.modelName}
            </p>
        </>
    );
}
