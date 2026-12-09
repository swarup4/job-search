"use client";

import { useCallback, useMemo } from "react";
import { useSelector } from "react-redux";
import Link from "next/link";
import { AlertTriangle, ArrowRight, Briefcase, CheckCheck, ChevronRight, FileCheck2, Send } from "lucide-react";
import { PageHeader } from "@/layout/PageHeader";
import { StatCard } from "@/component/StatCard";
import { JobCard } from "@/component/JobCard";
import { PipelineColumn } from "@/component/PipelineColumn";
import { AnalysisProgress, AnalyzeNewJobs, useAnalysis } from "@/component/Analysis";
import { Panel } from "@/component/ui/panel";
import { buttonVariants } from "@/component/ui/button";
import { COLUMNS, usePipeline } from "@/hooks/usePipeline";
import { useRefreshStatus } from "@/hooks/useStatus";
import { ROUTES } from "@/routes";
import { selectStatus } from "@/store/status/statusSlice";
import { cn } from "@/util/helper";

/**
 * The Pipeline board, on the API: counts per column, each column's newest jobs with
 * their match scores, and the review gate. A client page because the bearer token
 * lives in sessionStorage, which a server component cannot read.
 */
export default function Page() {
    const board = usePipeline();
    const refreshStatus = useRefreshStatus();
    // When an analysis finishes, reload so the analyzed jobs show their scores, and
    // the badges pick up the keyword choices it created.
    const { reload } = board;
    const analysis = useAnalysis(
        useCallback(async () => {
            await reload();
            await refreshStatus();
        }, [reload, refreshStatus])
    );
    const ready = board.status === "ready";
    // Totals and the unscored count come from the status store, like every number
    // outside a list; "—" until the first read lands.
    const status = useSelector(selectStatus);
    const counts = status.syncedAt ? status.pipeline : null;
    const names = useMemo(
        () => Object.fromEntries(Object.values(board.columns ?? {}).flatMap((column) => column.cards.map((card) => [card.id, card]))),
        [board.columns]
    );

    return (
        <>
            <PageHeader title="Pipeline" subtitle="Every job discovery found, and where each one stands.">
                {status.syncedAt ? <AnalyzeNewJobs analysis={analysis} unscored={status.jobs.unscored} /> : null}
            </PageHeader>

            <div className="grid grid-cols-[minmax(0,1fr)] gap-5 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard icon={Briefcase} value={counts?.new ?? "—"} label="New" />
                <StatCard icon={CheckCheck} value={counts?.shortlisted ?? "—"} label="Reviewed" tone="muted" />
                <StatCard icon={FileCheck2} value={counts?.staged ?? "—"} label="Resumes tailored" tone="muted" />
                <StatCard icon={Send} value={counts?.applied ?? "—"} label="Applied" tone="muted" />
            </div>

            <AnalysisProgress analysis={analysis} names={names} />

            <ReviewGate />

            {board.status === "error" ? (
                <Panel className="mt-6 flex items-start gap-2 px-5 py-4 text-[13px] text-risk-ink">
                    <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
                    {board.error}
                </Panel>
            ) : null}

            {board.status === "loading" ? (
                <p className="mt-6 text-[13px] text-muted-foreground">Loading the pipeline…</p>
            ) : null}

            {ready ? (
                <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-5 md:grid-cols-2 xl:grid-cols-5">
                    {COLUMNS.map((column) => {
                        const data = board.columns[column.key];
                        return (
                            <PipelineColumn
                                key={column.key}
                                label={column.label}
                                empty={column.empty}
                                count={data.count}
                                cards={data.cards}
                                loadingMore={data.loadingMore}
                                error={data.error}
                                onMore={() => board.loadMore(column.key, data.cards.length)}
                            />
                        );
                    })}
                </div>
            ) : null}

            {ready ? (
                <SetAsideJobs data={board.columns.setAside} onMore={(shown) => board.loadMore("setAside", shown)} />
            ) : null}
        </>
    );
}

/**
 * Jobs a gate set aside before any comparison, kept out of the columns so New holds
 * only what is worth a look. Folded until opened; each card says why it was set aside.
 */
function SetAsideJobs({ data, onMore }) {
    if (!data?.count) return null;
    const remaining = data.count - data.cards.length;

    return (
        <details className="group mt-6">
            <summary className="flex cursor-pointer list-none items-center gap-2 px-1 text-[14px] font-medium text-muted-foreground hover:text-foreground">
                <ChevronRight className="size-[15px] transition-transform group-open:rotate-90" />
                Set aside
                <span className="grid h-5 min-w-5 place-items-center rounded-pill bg-secondary px-1.5 text-[11px] font-semibold">
                    {data.count}
                </span>
                <span className="font-normal">outside your search targets, so not compared</span>
            </summary>
            <div className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2 xl:grid-cols-5">
                {data.cards.map((card) => (
                    <JobCard key={card.id} card={card} />
                ))}
            </div>
            {data.error ? <p className="mt-2 px-1 text-[12px] text-risk-ink">{data.error}</p> : null}
            {remaining > 0 ? (
                <button
                    type="button"
                    onClick={() => onMore(data.cards.length)}
                    disabled={data.loadingMore}
                    className="mt-3 rounded-md border border-dashed border-border px-4 py-2.5 text-[12.5px] text-muted-foreground transition-colors hover:border-primary hover:text-primary disabled:cursor-wait disabled:opacity-60"
                >
                    {data.loadingMore ? "Loading…" : `Show more (${remaining} left)`}
                </button>
            ) : null}
        </details>
    );
}

/** The approval gate — the one coloured surface on the page. Hidden when nothing waits. */
function ReviewGate() {
    // The same numbers the header and sidebar show, loaded once by the shell.
    const { badges: pending } = useSelector(selectStatus);
    const total = pending.keywordSelections + pending.staged;
    if (!total) return null;

    const parts = [];
    if (pending.keywordSelections) {
        parts.push(`${pending.keywordSelections} keyword selection${pending.keywordSelections === 1 ? "" : "s"}`);
    }
    if (pending.staged) {
        parts.push(`${pending.staged} application${pending.staged === 1 ? "" : "s"} to submit`);
    }

    return (
        <Panel className="mt-5 overflow-hidden">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3 bg-attention px-5 py-4">
                <div className="grid size-11 shrink-0 place-items-center rounded-md bg-attention-solid text-primary-foreground">
                    <span className="text-[18px] font-bold">{total}</span>
                </div>
                <div className="min-w-0">
                    <p className="text-[16px] font-semibold text-attention-ink">Pending your review</p>
                    <p className="mt-0.5 text-[13px] text-attention-muted">
                        {parts.join(" · ")}. Nothing moves forward without you.
                    </p>
                </div>
                <span className="grow" />
                {pending.staged ? (
                    <Link
                        href={ROUTES.applications}
                        className={cn(buttonVariants({ variant: "attentionQuiet", size: "sm" }))}
                    >
                        Review applications
                    </Link>
                ) : null}
                {pending.nextJobId ? (
                    <Link
                        href={ROUTES.keywords(pending.nextJobId, "board")}
                        className={cn(buttonVariants({ variant: "attention", size: "sm" }))}
                    >
                        Select keywords
                        <ArrowRight />
                    </Link>
                ) : null}
            </div>
        </Panel>
    );
}
