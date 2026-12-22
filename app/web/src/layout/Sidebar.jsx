"use client";

import { Fragment, Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useSelector } from "react-redux";
import {
    ChartNoAxesColumn,
    Columns3, FileText, ListFilter, ScanText, Search, Send, Settings2, UserRound, Database, Cpu, Workflow,
} from "lucide-react";
import { SidebarIdentity } from "@/component/SidebarIdentity";
import { NAV, NAV_GROUP_LABEL, ROUTES, sectionFor } from "@/routes";
import { getTierSettings } from "@/services";
import { ago, cn } from "@/util/helper";
import { ThinBar } from "@/component/Progress";
import { useRunWatch } from "@/hooks/useRunWatch";
import { activityOf, msOf, useActiveSteps } from "@/hooks/useSteps";
import { clock, timeLeft, useActivities } from "@/lib/progress";
import { useNow } from "@/hooks/useRun";

const ICON = {
    board: Columns3,
    search: Search,
    unprocessed: ScanText,
    process: Workflow,
    shortlist: ListFilter,
    applications: Send,
    insights: ChartNoAxesColumn,
    profile: UserRound,
    resume: FileText,
    settings: Settings2,
};

export function Sidebar() {
    return (
        <aside className="hidden w-[248px] shrink-0 flex-col gap-5 lg:flex">
            <div className="panel overflow-hidden">
                <SidebarIdentity />

                {/* useSearchParams needs a boundary, or a static page cannot prerender. */}
                <Suspense fallback={<Nav active={null} />}>
                    <RoutedNav />
                </Suspense>
            </div>

            <AgentPanel />

            <div className="panel">
                <div className="flex items-center gap-2 px-5 py-3.5">
                    <Database className="size-[13px] text-muted-foreground" />
                    <span className="text-[12px] text-muted-foreground">MongoDB · one store</span>
                </div>
            </div>
        </aside>
    );
}

// A finished run says so in its row for this long, then the row goes back to idle.
const DONE_FOR_MS = 10_000;

// How long each job step usually takes on this machine, before any timing is kept.
const STEP_KIND = {
    process: { kind: "process", label: "Process jobs", fallbackMs: 90_000 },
    match: { kind: "match", label: "Match & score", fallbackMs: 90_000 },
    tailor: { kind: "tailor", label: "Resume tailor", fallbackMs: 90_000 },
    interviewPrep: { kind: "interview", label: "Interview prep", fallbackMs: 60_000 },
};

/**
 * Each agent: live while it runs, else what it last did. The job steps come from their
 * records on the server, so a step started in another tab or from Claude Code shows
 * here too; discovery is not a job step and follows its run. The dashboard is one page,
 * so this panel is where work stays visible while you are elsewhere.
 */
function AgentPanel() {
    const { syncedAt, discovery, jobs, badges } = useSelector((state) => state.status);
    const model = useGenerationModel();
    const loaded = Boolean(syncedAt);
    const discoveryRun = useRunWatch("discovery");
    const active = useActiveSteps() ?? [];
    const activities = useActivities();
    const stepRunning = active.some((step) => step.state === "running");
    const timedRunning = Object.values(activities).some((a) => a.status === "running");
    const now = useNow(discoveryRun?.status === "running" || stepRunning || timedRunning);

    const timed = (kind) =>
        Object.values(activities)
            .filter((a) => a.kind === kind)
            .sort((a, b) => b.startedAt - a.startedAt)[0];
    const steps = (name) => active.filter((step) => step.step === name);

    const rows = [
        runRow("Discovery", discoveryRun, now, ROUTES.settings, "companies", {
            note: discovery.lastRunAt ? `ran ${ago(discovery.lastRunAt)}` : "never run",
            ok: Boolean(discovery.lastRunAt) && discovery.failed === 0,
        }),
        stepRow("process", steps("process"), now, { note: "idle", ok: true }),
        stepRow("match", steps("match"), now, {
            note: jobs.unscored ? `${jobs.unscored} unscored` : "up to date",
            ok: true,
        }),
        stepRow("tailor", steps("tailor"), now, {
            note: badges.keywordSelections ? `${badges.keywordSelections} waiting` : "idle",
            ok: true,
        }),
        ...(steps("interviewPrep").length ? [stepRow("interviewPrep", steps("interviewPrep"), now, null)] : []),
        ...["reindex", "cuts"]
            .map((kind) => timed(kind))
            .filter((a) => a && (a.status === "running" || now - a.finishedAt < DONE_FOR_MS))
            .map((a) => timedRow(a.label, a, now, null)),
        // Status transitions are manual today; the agent that would make them is Phase 8.
        { name: "Tracking", note: "not built", ok: false },
    ];

    return (
        <div className="panel">
            <div className="border-b border-border px-5 py-3.5">
                <h2 className="text-[13px] font-medium">Agents</h2>
            </div>
            <ul className="px-5 py-2">
                {rows.map((a) => (
                    <li key={a.name} className="border-b border-border/60 py-2.5 last:border-b-0">
                        <AgentRow agent={a} loaded={loaded} />
                    </li>
                ))}
            </ul>
            <div className="flex items-center gap-2 border-t border-border px-5 py-3">
                <Cpu className="size-[13px] text-muted-foreground" />
                <span className="truncate text-[12px] text-muted-foreground">{model}</span>
            </div>
        </div>
    );
}

function AgentRow({ agent, loaded }) {
    const body = (
        <>
            <div className="flex items-center gap-2.5">
                <span
                    className={cn(
                        "size-2 shrink-0 rounded-full",
                        agent.tone === "risk" ? "bg-risk-solid" : loaded && agent.ok ? "bg-primary" : "bg-muted-foreground"
                    )}
                />
                <span className="text-[13px] font-medium">{agent.name}</span>
                <span className="grow" />
                <span className={cn("text-[12px]", agent.pct != null ? "font-medium text-primary" : "text-muted-foreground")}>
                    {loaded || agent.pct != null ? agent.note : "—"}
                </span>
            </div>
            {agent.pct != null ? <ThinBar pct={agent.pct} pending={agent.pending} live={!agent.over} tone={agent.over ? "attention" : "primary"} className="mt-2" /> : null}
            {agent.detail ? (
                <div className={cn("mt-1.5 text-[12px]", agent.tone === "risk" ? "text-risk-ink" : "text-muted-foreground")}>
                    {agent.detail}
                </div>
            ) : null}
        </>
    );
    if (!agent.href) return body;
    return (
        <Link href={agent.href} className="block rounded-sm hover:opacity-80">
            {body}
        </Link>
    );
}

/** A batch run's row: live while it runs, a short "Done" after, else `idle`. */
function runRow(name, run, now, href, noun, idle) {
    if (run?.status === "running") {
        const left = timeLeft(run.durations, run.total - run.done);
        return {
            name,
            ok: true,
            href,
            note: `${run.done} of ${run.total || "…"}`,
            pct: run.total ? (run.done / run.total) * 100 : 0,
            pending: run.total && run.working ? 100 / run.total : 0,
            detail: `${clock(now - run.startedAt)} elapsed · ${left != null ? `~${clock(left)} left` : "timing…"}`,
        };
    }
    if (run?.finishedAt && now - run.finishedAt < DONE_FOR_MS) {
        const ok = run.done - run.failed;
        return {
            ...idle,
            name,
            href,
            note: run.status === "failed" ? "stopped" : "done",
            tone: run.failed ? "risk" : undefined,
            detail: `Done · ${ok} ${noun} in ${clock(run.finishedAt - run.startedAt)}${run.failed ? ` · ${run.failed} failed` : ""}`,
        };
    }
    return { ...idle, name };
}

/**
 * One job step's row, from the server's records: the running one timed against how
 * long it usually takes and linked to its job, or the one that just finished.
 */
function stepRow(name, records, now, idle) {
    const { kind, label, fallbackMs } = STEP_KIND[name];
    const running = records.filter((record) => record.state === "running");
    const shown = running[0] ?? records[records.length - 1];
    if (!shown) return { ...(idle ?? { note: "idle", ok: true }), name: label };

    const job = [shown.title, shown.company].filter(Boolean).join(" · ");
    const href = ROUTES.job(shown.jobId);
    if (shown.state === "running") {
        const row = timedRow(label, activityOf(shown, { kind, label, fallbackMs }), now, idle);
        const more = running.length > 1 ? ` · ${running.length - 1} more` : "";
        return { ...row, href, detail: `${job}${more} · ${row.detail}` };
    }
    // The server lists a finished step only for a moment after it ends.
    if (shown.state === "failed")
        return { name: label, ok: false, tone: "risk", note: "failed", href, detail: `${job}: ${shown.error ?? "failed"}` };
    const took = msOf(shown.finishedAt) - msOf(shown.startedAt);
    return { name: label, ok: true, note: "done", href, detail: Number.isNaN(took) ? job : `${job} · took ${clock(took)}` };
}

/** A single long call's row: time against how long it usually takes. */
function timedRow(name, activity, now, idle) {
    if (activity?.status === "running") {
        const elapsed = now - activity.startedAt;
        const over = elapsed > activity.expectedMs;
        return {
            name,
            ok: true,
            note: "running",
            pct: Math.min(95, (elapsed / activity.expectedMs) * 100),
            over,
            detail: `${clock(elapsed)} ${over ? `· usually ${clock(activity.expectedMs)}` : `of about ${clock(activity.expectedMs)}`}`,
        };
    }
    if (activity?.finishedAt && now - activity.finishedAt < DONE_FOR_MS) {
        const failed = activity.status === "failed";
        return {
            ...idle,
            name,
            ok: !failed,
            tone: failed ? "risk" : undefined,
            note: failed ? "failed" : "done",
            detail: failed ? activity.error : `Took ${clock(activity.finishedAt - activity.startedAt)}`,
        };
    }
    return { ...(idle ?? { note: "idle", ok: true }), name };
}

/** The model the AI tier is actually configured with, or why it cannot say. */
function useGenerationModel() {
    const [label, setLabel] = useState("…");

    useEffect(() => {
        let live = true;
        getTierSettings()
            .then(({ models }) => {
                const where = models.generationHost === "localhost" ? "local" : models.generationHost;
                if (live) setLabel(`${models.generation} · ${where}`);
            })
            .catch(() => live && setLabel("AI tier offline"));
        return () => {
            live = false;
        };
    }, []);

    return label;
}

/** A job page highlights the section it was opened from; every other page, its own. */
function RoutedNav() {
    const pathname = usePathname();
    const from = useSearchParams().get("from");
    return <Nav active={activeHref(pathname, from)} />;
}

function activeHref(pathname, from) {
    if (pathname.startsWith("/jobs/")) return sectionFor(from);
    const item = NAV.find(({ href }) =>
        href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`)
    );
    return item?.href ?? null;
}

function Nav({ active }) {
    const { badges } = useSelector((state) => state.status);
    return (
        <nav className="p-2">
            {NAV.map((item, i) => {
                const Icon = ICON[item.icon];
                const isActive = active === item.href;
                const badge = item.badgeKey ? badges[item.badgeKey] : null;
                const startsGroup = item.group && item.group !== NAV[i - 1]?.group;
                return (
                    <Fragment key={item.href}>
                        {startsGroup ? (
                            <p className="mx-3 mt-3 mb-1.5 border-t border-border pt-3 text-[12px] font-medium tracking-wide text-muted-foreground uppercase">
                                {NAV_GROUP_LABEL[item.group]}
                            </p>
                        ) : null}
                        <Link
                            href={item.href}
                            className={cn(
                                "flex items-center gap-3 rounded-md border px-3 py-[10px] text-[14px] transition",
                                isActive
                                    ? "btn-glass btn-glass--tint font-medium text-accent-foreground"
                                    : "border-transparent text-muted-foreground hover:border-glass-rule hover:bg-glass-strong hover:text-foreground hover:shadow-soft"
                            )}
                        >
                            <Icon className={cn("size-[17px] shrink-0", isActive && "text-primary")} />
                            <span className="grow">{item.label}</span>
                            {badge ? (
                                <span
                                    className={cn(
                                        "grid h-5 min-w-5 place-items-center rounded-pill px-1.5 text-[12px] font-semibold",
                                        item.badgeKey === "pending"
                                            ? "bg-attention-gloss text-primary-foreground"
                                            : "bg-primary text-primary-foreground"
                                    )}
                                >
                                    {badge}
                                </span>
                            ) : null}
                        </Link>
                    </Fragment>
                );
            })}
        </nav>
    );
}


/**
 * The same links and badges for screens too narrow for the sidebar (below `lg`): one
 * row under the header that scrolls sideways rather than wrapping.
 */
export function MobileNav() {
    return (
        <Suspense fallback={<MobileLinks active={null} />}>
            <RoutedMobileNav />
        </Suspense>
    );
}

function RoutedMobileNav() {
    const pathname = usePathname();
    const from = useSearchParams().get("from");
    return <MobileLinks active={activeHref(pathname, from)} />;
}

function MobileLinks({ active }) {
    const { badges } = useSelector((state) => state.status);
    return (
        <nav
            aria-label="Sections"
            className="border-b border-border bg-card lg:hidden"
        >
            <div className="mx-auto flex max-w-[1560px] gap-1.5 overflow-x-auto px-4 py-2 sm:px-6">
                {NAV.map((item, i) => {
                    const Icon = ICON[item.icon];
                    const isActive = active === item.href;
                    const badge = item.badgeKey ? badges[item.badgeKey] : null;
                    const startsGroup = item.group && item.group !== NAV[i - 1]?.group;
                    return (
                        <Link
                            key={item.href}
                            href={item.href}
                            className={cn(
                                "flex shrink-0 items-center gap-2 rounded-pill border px-3 py-2 text-[13px] whitespace-nowrap transition",
                                // No room for a heading in one scrolling row: a hairline divider instead.
                                startsGroup &&
                                    "relative ml-3 before:absolute before:inset-y-1.5 before:-left-2.5 before:w-px before:bg-border",
                                isActive
                                    ? "btn-glass btn-glass--tint font-medium text-accent-foreground"
                                    : "border-transparent text-muted-foreground hover:border-glass-rule hover:bg-glass-strong hover:text-foreground hover:shadow-soft"
                            )}
                        >
                            <Icon className={cn("size-[15px] shrink-0", isActive && "text-primary")} />
                            {item.label}
                            {badge ? (
                                <span
                                    className={cn(
                                        "grid h-5 min-w-5 place-items-center rounded-pill px-1.5 text-[12px] font-semibold",
                                        item.badgeKey === "pending"
                                            ? "bg-attention-gloss text-primary-foreground"
                                            : "bg-primary text-primary-foreground"
                                    )}
                                >
                                    {badge}
                                </span>
                            ) : null}
                        </Link>
                    );
                })}
            </div>
        </nav>
    );
}
