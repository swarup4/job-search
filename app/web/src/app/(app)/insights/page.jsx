"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Hourglass, RotateCw, Send, Sparkles, Target } from "lucide-react";

import { PageHeader } from "@/layout/PageHeader";
import { StatCard } from "@/component/StatCard";
import { OutcomeChip } from "@/component/ApplicationOutcome";
import { Button } from "@/component/ui/button";
import { Panel, PanelBody, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { Tooltip } from "@/component/ui/tooltip";
import { ApiError, getInsights, getSkillGaps } from "@/services";
import { ROUTES } from "@/routes";
import { cn, SOURCE_LABEL } from "@/util/helper";

const STAGE_LABEL = {
    shortlisted: "Shortlisted",
    staged: "Staged",
    applied: "Applied",
    screening: "Screening",
    interview: "Interview",
    offer: "Offer",
};

/**
 * Where applications go and where they stall, from your own rows: the funnel, replies
 * by source, days per stage, the applications gone quiet, and the skills your scored
 * jobs keep asking for. Every number is counted by the API; nothing here estimates.
 */
export default function Page() {
    const [state, setState] = useState({ status: "loading" });
    const loading = useRef(false);

    function load() {
        setState({ status: "loading" });
        Promise.all([getInsights(), getSkillGaps()])
            .then(([insights, gaps]) => setState({ status: "ready", insights, gaps }))
            .catch((failure) =>
                setState({
                    status: "error",
                    error: failure instanceof ApiError ? failure.message : "Could not load your insights.",
                })
            );
    }

    useEffect(() => {
        // A ref, not state: React's development double-mount fires the effect twice.
        if (loading.current) return;
        loading.current = true;
        load();
    }, []);

    return (
        <>
            <PageHeader
                title="Insights"
                subtitle="Where your applications go, where they stall, and which skills your jobs keep asking for."
            />

            {state.status === "loading" ? (
                <Panel>
                    <PanelBody className="py-8 text-[13px] text-muted-foreground">Counting…</PanelBody>
                </Panel>
            ) : state.status === "error" ? (
                <Panel className="flex items-center gap-3 px-5 py-4 text-[13px] text-risk-ink">
                    <AlertTriangle className="size-[14px] shrink-0" />
                    <span className="grow">{state.error}</span>
                    <Button variant="outline" size="sm" onClick={load}>
                        <RotateCw />
                        Try again
                    </Button>
                </Panel>
            ) : (
                <Report insights={state.insights} gaps={state.gaps} />
            )}
        </>
    );
}

function Report({ insights, gaps }) {
    const reached = Object.fromEntries(insights.funnel.map((step) => [step.stage, step.count]));
    const submitted = insights.responseBySource.reduce((sum, row) => sum + row.submitted, 0);
    const responded = insights.responseBySource.reduce((sum, row) => sum + row.responded, 0);
    const funnel = funnelRows(insights.funnel);
    const drop = funnel.find((row) => row.emphasis);

    return (
        <div className="flex flex-col gap-5">
            <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard icon={Send} value={reached.applied ?? 0} label="Submitted" />
                <StatCard
                    icon={Target}
                    value={submitted ? `${Math.round((responded / submitted) * 100)}%` : "—"}
                    label="Got a reply"
                    note={submitted ? `${responded} of ${submitted}` : null}
                />
                <StatCard icon={Sparkles} value={reached.interview ?? 0} label="Reached an interview" tone="attention" />
                <StatCard
                    icon={Hourglass}
                    value={insights.quiet.length}
                    label={`Quiet ${insights.quietAfterDays}+ days`}
                    tone={insights.quiet.length ? "risk" : "muted"}
                />
            </div>

            <div className="grid grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-2">
                <Panel>
                    <PanelHeader>
                        <PanelTitle>Funnel</PanelTitle>
                        <span className="text-[12px] text-muted-foreground">
                            applications that reached each stage · % of the stage before
                        </span>
                    </PanelHeader>
                    <PanelBody className="py-5">
                        <Bars rows={funnel} max={Math.max(1, ...insights.funnel.map((step) => step.count))} />
                        {drop ? (
                            <p className="mt-3 text-[12.5px] text-attention-ink">
                                Biggest drop: {drop.from} → {drop.label}, {drop.pct}% made it.
                            </p>
                        ) : null}
                    </PanelBody>
                </Panel>

                <Panel>
                    <PanelHeader>
                        <PanelTitle>Replies by source</PanelTitle>
                        <span className="text-[12px] text-muted-foreground">viewed, screening, interview, offer or rejected</span>
                    </PanelHeader>
                    <PanelBody className="py-5">
                        {insights.responseBySource.length ? (
                            <Bars
                                rows={insights.responseBySource.map((row) => ({
                                    key: row.source,
                                    label: SOURCE_LABEL[row.source] ?? row.source,
                                    value: row.rate ?? 0,
                                    text: `${Math.round((row.rate ?? 0) * 100)}%`,
                                    tip: `${row.responded} of ${row.submitted} submitted got a reply`,
                                }))}
                                max={1}
                            />
                        ) : (
                            <Empty>Nothing submitted yet.</Empty>
                        )}
                    </PanelBody>
                </Panel>
            </div>

            <Panel>
                <PanelHeader>
                    <PanelTitle>Days in each stage</PanelTitle>
                    <span className="text-[12px] text-muted-foreground">median, until the next move</span>
                </PanelHeader>
                <PanelBody className="grid grid-cols-2 gap-4 py-5 sm:grid-cols-3 xl:grid-cols-6">
                    {Object.entries(STAGE_LABEL).map(([stage, label]) => {
                        const days = insights.medianDays[stage];
                        return (
                            <div key={stage}>
                                <div className="text-[22px] font-semibold leading-none">
                                    {days == null ? "—" : days}
                                    {days == null ? null : <span className="ml-1 text-[13px] font-normal text-muted-foreground">d</span>}
                                </div>
                                <div className="mt-1.5 text-[12.5px] text-muted-foreground">{label}</div>
                            </div>
                        );
                    })}
                </PanelBody>
            </Panel>

            <div className="grid grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-2">
                <Panel className="overflow-hidden">
                    <PanelHeader>
                        <PanelTitle>Gone quiet</PanelTitle>
                        <span className="text-[12px] text-muted-foreground">
                            open, no change for {insights.quietAfterDays}+ days
                        </span>
                    </PanelHeader>
                    {insights.quiet.length ? (
                        <table className="w-full text-left">
                            <tbody>
                                {insights.quiet.map((row, i) => (
                                    <tr key={row.id} className={i < insights.quiet.length - 1 ? "border-b border-border" : ""}>
                                        <td className="px-5 py-3">
                                            <Link
                                                href={ROUTES.job(row.jobId, "applications")}
                                                className="text-[14px] font-medium hover:text-primary"
                                            >
                                                {row.title}
                                            </Link>
                                            <p className="mt-0.5 text-[12.5px] text-muted-foreground">{row.company}</p>
                                        </td>
                                        <td className="px-5 py-3">
                                            <OutcomeChip status={row.status} />
                                        </td>
                                        <td className="px-5 py-3 text-right text-[13px] text-muted-foreground">
                                            {row.daysQuiet} days
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    ) : (
                        <PanelBody>
                            <Empty>Nothing has gone quiet.</Empty>
                        </PanelBody>
                    )}
                </Panel>

                <Panel>
                    <PanelHeader>
                        <PanelTitle>Skills your jobs ask for</PanelTitle>
                        <span className="text-[12px] text-muted-foreground">
                            missing across {gaps.scoredJobs} scored job{gaps.scoredJobs === 1 ? "" : "s"}
                        </span>
                    </PanelHeader>
                    <PanelBody className="py-5">
                        {gaps.gaps.length ? (
                            <Bars
                                rows={gaps.gaps.map((gap) => ({
                                    key: gap.key,
                                    label: gap.label,
                                    value: gap.jobs,
                                    text: String(gap.jobs),
                                    tip: [
                                        `Missing in ${gap.jobs} job${gap.jobs === 1 ? "" : "s"}`,
                                        gap.shortlisted ? `${gap.shortlisted} you shortlisted` : null,
                                        gap.nearMisses
                                            ? `${gap.nearMisses}× your profile may already cover it in other words`
                                            : null,
                                    ]
                                        .filter(Boolean)
                                        .join(" · "),
                                }))}
                                max={Math.max(1, ...gaps.gaps.map((gap) => gap.jobs))}
                            />
                        ) : (
                            <Empty>No missing keywords yet. Score some jobs first.</Empty>
                        )}
                    </PanelBody>
                </Panel>
            </div>
        </div>
    );
}

/**
 * The funnel as Bars rows, each after the first carrying the share of the stage before.
 * The API counts an application at every stage up to the furthest it reached, so the
 * counts never rise and count ÷ previous is that step's conversion. The lowest share is
 * flagged as the biggest drop — only when it is a real drop from a non-empty stage.
 */
function funnelRows(steps) {
    const rows = steps.map((step, i) => {
        const label = STAGE_LABEL[step.stage] ?? step.stage;
        const prev = i > 0 ? steps[i - 1] : null;
        const pct = prev?.count ? Math.round((step.count / prev.count) * 100) : null;
        const from = prev ? STAGE_LABEL[prev.stage] ?? prev.stage : null;
        const reached = `${step.count} application${step.count === 1 ? "" : "s"} reached ${label.toLowerCase()}`;
        return {
            key: step.stage,
            label,
            from,
            pct,
            value: step.count,
            text: pct == null ? String(step.count) : `${step.count} · ${pct}%`,
            tip: pct == null ? reached : `${reached} — ${pct}% of the ${prev.count} at ${from.toLowerCase()}`,
            emphasis: false,
        };
    });
    const worst = rows.reduce((low, row) => (row.pct != null && row.pct < 100 && (!low || row.pct < low.pct) ? row : low), null);
    if (worst) worst.emphasis = true;
    return rows;
}

/**
 * One series of horizontal bars: label, a thin bar in the primary color anchored at the
 * left, and the value in text ink. Each row is its own hover target with the full figure.
 * A row with `emphasis` shows its value in attention ink; the caller names why in text.
 */
function Bars({ rows, max }) {
    return (
        <ul className="flex flex-col gap-2">
            {rows.map((row) => (
                <li key={row.key}>
                    <Tooltip content={row.tip} focusable className="block w-full">
                        <div className="grid grid-cols-[minmax(0,120px)_minmax(0,1fr)_84px] items-center gap-3 rounded-sm px-1 py-1 hover:bg-secondary/60">
                            <span className="truncate text-[13px]">{row.label}</span>
                            <span className="h-2.5 rounded-sm bg-secondary">
                                <span
                                    className="block h-full rounded-sm bg-primary"
                                    style={{ width: `${Math.max(row.value > 0 ? 2 : 0, (row.value / max) * 100)}%` }}
                                />
                            </span>
                            <span
                                className={cn(
                                    "text-right text-[13px] tabular-nums",
                                    row.emphasis ? "font-medium text-attention-ink" : "text-muted-foreground"
                                )}
                            >
                                {row.text}
                            </span>
                        </div>
                    </Tooltip>
                </li>
            ))}
        </ul>
    );
}

function Empty({ children }) {
    return <p className="text-[13px] text-muted-foreground">{children}</p>;
}
