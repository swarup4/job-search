"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCheck, MessagesSquare, RefreshCw, Sparkles } from "lucide-react";

import { ApiError, buildInterviewPrep, completeInterviewPrep, getInterviewPrep } from "@/services";
import { Button } from "@/component/ui/button";
import { Dialog, DialogFooter } from "@/component/ui/dialog";
import { Panel, PanelBody, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { toast } from "@/component/ui/toast";
import { TimedBar } from "@/component/Progress";
import { roughly, track, useActivity } from "@/lib/progress";
import { activityOf, useJobSteps } from "@/hooks/useSteps";
import { cn } from "@/util/helper";
import { renderMarkdown } from "@/util/markdown";

// A build another tab or an earlier page load started: its record does not name the round.
const TIMING = { kind: "interview", label: "Interview prep", fallbackMs: 180_000 };

/** The application stages a pack is offered at: from staged until the outcome is settled. */
export const PREP_STAGES = new Set(["staged", "applied", "viewed", "screening", "interview", "offer"]);

/** The rounds an interview usually has, in order, and roughly how long each takes to prepare. */
const ROUNDS = [
    {
        key: "screening",
        label: "HR screening",
        about: "Why this job and this company, salary and notice period, with sourced facts about the company.",
        fallbackMs: 90_000,
    },
    {
        key: "technical",
        label: "Technical",
        about: "Questions on every skill in the job description, coding questions reported at the company, and an honest answer for each skill you lack. The longest round to prepare.",
        fallbackMs: 300_000,
    },
    {
        key: "design",
        label: "System design",
        about: "Design and security questions built around this job's product, with published ones on scaling and databases.",
        fallbackMs: 90_000,
    },
    {
        key: "behavioural",
        label: "Behavioural",
        about: "Teamwork, conflict and ownership, with lines of your own resume to answer from.",
        fallbackMs: 120_000,
    },
];

/**
 * Interview prep for one job, a tab per round: questions with answers on every requirement
 * of the posting, your own bullets to answer from, an honest answer for each gap, and
 * sourced facts about the company. Each round is built when you ask for it, stored while
 * you prepare, and deleted when you mark the prep complete.
 */
export function InterviewPrep({ jobId }) {
    const [pack, setPack] = useState(undefined);
    const [error, setError] = useState(null);
    const [building, setBuilding] = useState(false);
    const [confirming, setConfirming] = useState(false);
    const [completing, setCompleting] = useState(false);
    // The step's record outlives this page: a build started before a reload, or in
    // another tab, still shows its bar.
    const { steps } = useJobSteps(jobId);
    const record = steps?.interviewPrep;
    const local = useActivity(`interview:${jobId}`);
    const elsewhere = record?.state === "running" ? activityOf(record, TIMING) : null;
    // This page's own call knows its round, so its estimate is the better one.
    const activity = local?.status === "running" ? local : elsewhere;
    const inFlight = building || activity != null;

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

    async function build({ key, label, fallbackMs }) {
        setBuilding(true);
        try {
            setPack(
                await track(`interview:${jobId}`, () => buildInterviewPrep(jobId, key), {
                    kind: `interview-${key}`,
                    label,
                    fallbackMs,
                })
            );
            toast.success(`${label} prep ready.`);
        } catch (failure) {
            toast.error(failure instanceof ApiError ? failure.message : "Could not build the prep.");
        } finally {
            setBuilding(false);
        }
    }

    async function complete() {
        setCompleting(true);
        try {
            await completeInterviewPrep(jobId);
            setPack(null);
            setConfirming(false);
            toast.success("Prep complete. Its questions were deleted.");
        } catch (failure) {
            toast.error(failure instanceof ApiError ? failure.message : "Could not complete the prep.");
        } finally {
            setCompleting(false);
        }
    }

    return (
        <Panel>
            <PanelHeader>
                <MessagesSquare className="size-[16px] text-primary" />
                <PanelTitle>Interview prep</PanelTitle>
                <span className="grow" />
                {pack ? (
                    <Button size="sm" variant="outline" onClick={() => setConfirming(true)} disabled={inFlight}>
                        <CheckCheck />
                        Mark as complete
                    </Button>
                ) : null}
            </PanelHeader>
            <PanelBody className="flex flex-col gap-5">
                {inFlight ? (
                    <TimedBar
                        activity={activity}
                        doing={activity === local ? `Preparing ${local.label}` : "Preparing"}
                        done="Prep ready"
                    />
                ) : null}
                {error ? <p className="text-[12.5px] text-risk-ink">{error}</p> : null}
                {pack === undefined && !error ? (
                    <p className="text-13 text-muted-foreground">Loading…</p>
                ) : null}
                {pack !== undefined ? <Rounds pack={pack} onBuild={build} inFlight={inFlight} /> : null}
            </PanelBody>
            <Dialog
                open={confirming}
                onClose={() => setConfirming(false)}
                title="Mark this prep as complete?"
                description="The questions, answers and stories of every round are deleted. You can prepare again, but the questions will be new."
            >
                <DialogFooter>
                    <Button variant="outline" onClick={() => setConfirming(false)}>
                        Keep it
                    </Button>
                    <Button onClick={complete} disabled={completing}>
                        {completing ? "Deleting…" : "Complete and delete"}
                    </Button>
                </DialogFooter>
            </Dialog>
        </Panel>
    );
}

function Rounds({ pack, onBuild, inFlight }) {
    const [round, setRound] = useState("screening");
    const tabs = useRef({});
    const current = ROUNDS.find((item) => item.key === round);
    const groupsIn = (key) => (pack?.questionGroups ?? []).filter((group) => group.round === key);
    const groups = groupsIn(round);

    function onKeyDown(event) {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (!step) return;
        const at = ROUNDS.findIndex((item) => item.key === round);
        const next = ROUNDS[(at + step + ROUNDS.length) % ROUNDS.length].key;
        setRound(next);
        tabs.current[next].focus();
    }

    return (
        <>
            <div role="tablist" aria-label="Interview rounds" className="flex flex-wrap gap-1 border-b border-border">
                {ROUNDS.map(({ key, label }) => {
                    const count = groupsIn(key).reduce((total, group) => total + group.questions.length, 0);
                    return (
                        <button
                            key={key}
                            ref={(node) => {
                                tabs.current[key] = node;
                            }}
                            type="button"
                            role="tab"
                            id={`round-${key}`}
                            aria-selected={round === key}
                            aria-controls="round-panel"
                            tabIndex={round === key ? 0 : -1}
                            onClick={() => setRound(key)}
                            onKeyDown={onKeyDown}
                            className={cn(
                                "-mb-px border-b-2 px-4 py-2.5 text-[13.5px] font-medium transition-colors",
                                round === key
                                    ? "border-primary text-foreground"
                                    : "border-transparent text-muted-foreground hover:text-foreground"
                            )}
                        >
                            {label}
                            {count ? <span className="ml-2 text-[12px] text-muted-foreground">{count}</span> : null}
                        </button>
                    );
                })}
            </div>

            <div
                key={round}
                role="tabpanel"
                id="round-panel"
                aria-labelledby={`round-${round}`}
                className="flex flex-col gap-6"
            >
                {groups.length ? (
                    <>
                        <div className="flex flex-wrap items-center gap-3">
                            <p className="min-w-0 flex-1 text-[12px] text-muted-foreground">
                                {groups.some((group) => group.questions.some((item) => item.source))
                                    ? "Questions with a source link are copied from public lists and websites, some shortened. The rest are written"
                                    : "Written"}{" "}
                                by a local model ({pack.modelName}). Either can be wrong, so check an answer
                                before you rely on it.
                            </p>
                            <Button size="sm" variant="ghost" onClick={() => onBuild(current)} disabled={inFlight}>
                                <RefreshCw />
                                Prepare again
                            </Button>
                        </div>
                        {round === "screening" ? <CompanyFacts pack={pack} /> : null}
                        <Questions groups={groups} />
                        {round === "technical" ? <Gaps gaps={pack.gaps} /> : null}
                        {round === "behavioural" ? <Stories stories={pack.stories} /> : null}
                    </>
                ) : (
                    <div className="flex flex-col items-start gap-3">
                        <p className="text-[13.5px] leading-relaxed text-muted-foreground">
                            {current.about} Takes {roughly(current.fallbackMs)} on your local model.
                        </p>
                        <Button onClick={() => onBuild(current)} disabled={inFlight}>
                            <Sparkles />
                            {inFlight ? "Wait for the running round" : `Prepare ${current.label}`}
                        </Button>
                    </div>
                )}
            </div>
        </>
    );
}

function Questions({ groups }) {
    return groups.map((group) => (
        <section key={group.topic}>
            <h3 className="mb-2.5 text-13 font-medium">{group.topic}</h3>
            <div className="flex flex-col gap-2">
                {group.questions.map((item) => (
                    // Closed at first, so you can answer before you look.
                    <details key={item.question} className="rounded-sm border border-border px-4 py-3">
                        <summary className="cursor-pointer text-[13.5px] font-medium leading-relaxed">
                            {item.question}
                        </summary>
                        {item.source ? (
                            <>
                                {/* Escaped by markdown-it (html: false): see util/markdown.js. */}
                                <div
                                    className="jd-body mt-2.5"
                                    dangerouslySetInnerHTML={{ __html: renderMarkdown(item.answer) }}
                                />
                                <a
                                    href={item.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="mt-2.5 inline-block text-[12px] text-primary hover:underline"
                                >
                                    {item.source}
                                </a>
                            </>
                        ) : (
                            <p className="mt-2.5 text-[13.5px] leading-relaxed text-muted-foreground">
                                {item.answer || "No answer was kept for this one. Answer it in your own words."}
                            </p>
                        )}
                        {item.example ? (
                            <p className="mt-2.5 border-t border-border pt-2.5 text-13 leading-relaxed">
                                <span className="font-medium">From your resume: </span>
                                {item.example}
                            </p>
                        ) : null}
                    </details>
                ))}
            </div>
        </section>
    ));
}

function CompanyFacts({ pack }) {
    if (!pack.research?.length && !pack.researchNote) return null;
    return (
        <section>
            <h3 className="mb-2.5 text-13 font-medium">About the company</h3>
            {pack.research?.length ? (
                <ul className="list-disc space-y-1.5 pl-5 text-[13.5px] leading-relaxed">
                    {pack.research.map((item) => (
                        <li key={item.fact}>
                            {item.fact}{" "}
                            <a
                                href={item.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-[12px] text-primary hover:underline"
                            >
                                {item.source}
                            </a>
                        </li>
                    ))}
                </ul>
            ) : null}
            {pack.researchNote ? (
                <p className="mt-1.5 text-[12.5px] text-muted-foreground">{pack.researchNote}</p>
            ) : null}
        </section>
    );
}

function Gaps({ gaps }) {
    if (!gaps.length) return null;
    return (
        <section>
            <h3 className="mb-2.5 text-13 font-medium">If they ask about a gap</h3>
            <div className="flex flex-col gap-2.5">
                {gaps.map((gap) => (
                    <div key={gap.requirement} className="text-13 leading-relaxed">
                        <span className="font-medium">{gap.requirement}: </span>
                        {gap.answer}
                    </div>
                ))}
            </div>
        </section>
    );
}

function Stories({ stories }) {
    return (
        <section>
            <h3 className="mb-2.5 text-13 font-medium">
                Your stories
                <span className="ml-2 text-muted-foreground">{stories.length}</span>
            </h3>
            {stories.length ? (
                <div className="flex flex-col gap-3">
                    {stories.map((story) => (
                        <div key={story.requirement} className="rounded-sm border border-border p-4">
                            <p className="text-[13.5px] font-medium">{story.requirement}</p>
                            <dl className="mt-2 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-13 leading-relaxed">
                                <dt className="text-muted-foreground">Situation</dt>
                                <dd>{story.situation}</dd>
                                <dt className="text-muted-foreground">Action</dt>
                                <dd>{story.action}</dd>
                                <dt className="text-muted-foreground">Result</dt>
                                <dd className={story.result ? undefined : "text-muted-foreground"}>
                                    {story.result || "Your profile does not state one. Add the real outcome yourself."}
                                </dd>
                            </dl>
                            {story.evidence !== story.action ? (
                                <p className="mt-3 border-t border-border pt-2.5 text-[12px] text-muted-foreground">
                                    From your profile: “{story.evidence}”
                                </p>
                            ) : null}
                        </div>
                    ))}
                </div>
            ) : (
                <p className="text-[12.5px] text-muted-foreground">None that rest on a line of your profile.</p>
            )}
        </section>
    );
}
