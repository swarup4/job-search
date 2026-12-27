"use client";

import { Fragment, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useSelector } from "react-redux";
import {
    Building2, ChartNoAxesColumn, ChevronLeft,
    Columns3, FileText, ListFilter, ScanText, Search, Send, Settings2, UserRound, Database, Cpu, Workflow,
} from "lucide-react";
import { batchOf } from "@/component/Enrichment";
import { SidebarIdentity } from "@/component/SidebarIdentity";
import { NAV, NAV_GROUP_LABEL, ROUTES, sectionFor } from "@/routes";
import { getTierSettings } from "@/services";
import { ago, cn } from "@/util/helper";
import { ThinBar } from "@/component/Progress";
import { useRunWatch } from "@/hooks/useRunWatch";
import { useRefreshStatus } from "@/hooks/useStatus";
import { activityOf, msOf, useActiveSteps, useStepPush } from "@/hooks/useSteps";
import { clock, remember, timeLeft, useActivities } from "@/lib/progress";
import { useNow } from "@/hooks/useRun";
import { SIDEBAR_KEY } from "@/util/theme";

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
    companies: Building2,
    settings: Settings2,
};

const STREAM_WAIT_MS = 3000;

/**
 * One sidebar, two states: full, or a rail of icons (⌘B / Ctrl+B, or the edge button). The
 * width and the fade live in globals.scss under data-sidebar on <html>, which THEME_SCRIPT
 * restores before paint, so a collapsed sidebar never flashes open.
 */
export function Sidebar() {
    const [collapsed, toggle] = useCollapse();
    const push = useStepPush();
    const refreshStatus = useRefreshStatus();

    // The one place the status loads by itself: the stream's first push reads it, and so does
    // every step that starts or ends, whichever page is open.
    useEffect(() => {
        // A missed read keeps the last numbers; the next push reads again.
        const read = () => refreshStatus().catch(() => {});
        if (push) {
            read();
            return undefined;
        }
        // No push yet: the stream may not be connecting, and the numbers should still show.
        const fallback = setTimeout(read, STREAM_WAIT_MS);
        return () => clearTimeout(fallback);
    }, [push, refreshStatus]);

    return (
        <aside className="app-sidebar relative hidden shrink-0 flex-col gap-5 lg:flex">
            <button
                type="button"
                onClick={toggle}
                aria-expanded={!collapsed}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={`${collapsed ? "Expand" : "Collapse"} sidebar (⌘B)`}
                className="btn-glass absolute top-[25px] -right-3 z-10 grid size-6 place-items-center rounded-full text-muted-foreground hover:text-foreground"
            >
                <ChevronLeft className={cn("size-3.5 transition-transform", collapsed && "rotate-180")} />
            </button>

            <div className="panel overflow-hidden">
                <SidebarIdentity />

                {/* useSearchParams needs a boundary, or a static page cannot prerender. */}
                <Suspense fallback={<Nav active={null} />}>
                    <RoutedNav />
                </Suspense>
            </div>

            <AgentPanel />

            <div className="panel sidebar-extra">
                <div className="flex items-center gap-2 px-5 py-3.5">
                    <Database className="size-[13px] text-muted-foreground" />
                    <span className="text-[12px] text-muted-foreground">MongoDB · one store</span>
                </div>
            </div>
        </aside>
    );
}

function useCollapse() {
    // false until mounted: only the client can read what THEME_SCRIPT restored.
    const [collapsed, setCollapsed] = useState(false);
    useEffect(() => setCollapsed(document.documentElement.dataset.sidebar === "collapsed"), []);

    const toggle = useCallback(() => {
        const root = document.documentElement;
        const next = root.dataset.sidebar !== "collapsed";
        if (next) root.dataset.sidebar = "collapsed";
        else delete root.dataset.sidebar;
        try {
            localStorage.setItem(SIDEBAR_KEY, next ? "collapsed" : "open");
        } catch {
            // Private mode refuses storage: the toggle still applies for this visit.
        }
        setCollapsed(next);
    }, []);

    useEffect(() => {
        function onKey(event) {
            if (!(event.metaKey || event.ctrlKey) || event.shiftKey || event.altKey) return;
            if (event.key.toLowerCase() !== "b") return;
            if (event.target.closest?.("input, textarea, select, [contenteditable]")) return;
            event.preventDefault();
            toggle();
        }
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [toggle]);

    return [collapsed, toggle];
}

// A finished run says so in its row for this long, then the row goes back to idle.
const DONE_FOR_MS = 10_000;

const NO_STEPS = [];

// How long each job step usually takes on this machine, before any timing is kept.
const STEP_KIND = {
    process: { kind: "process", label: "Process jobs", fallbackMs: 90_000 },
    match: { kind: "match", label: "Match & score", fallbackMs: 90_000 },
    tailor: { kind: "tailor", label: "Resume tailor", fallbackMs: 90_000 },
    interviewPrep: { kind: "interview", label: "Interview prep", fallbackMs: 180_000 },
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
    const active = useActiveSteps() ?? NO_STEPS;
    const activities = useActivities();
    const stepRunning = active.some((step) => step.state === "running");
    const timedRunning = Object.values(activities).some((a) => a.status === "running");
    const processing = processingOf(useSelector((state) => state.processing));
    const now = useNow([discoveryRun, processing].some(isLive) || stepRunning || timedRunning);
    useLearnedTimes(active);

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
        // The run when there is one; a job being read by Analyze or Claude Code has only its step.
        isLive(processing)
            ? runRow("Process jobs", processing, now, ROUTES.unprocessed, "jobs", { note: "idle", ok: true })
            : stepRow("process", steps("process"), now, { note: "idle", ok: true }),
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
        <div className="panel overflow-hidden">
            <div className="sidebar-extra border-b border-border px-5 py-3.5">
                <h2 className="text-13 font-medium whitespace-nowrap">Agents</h2>
            </div>
            {/* Padding in the class, not a utility: it moves when the sidebar collapses. */}
            <ul className="sidebar-agents py-2">
                {rows.map((a) => (
                    <li key={a.name} title={`${a.name}: ${a.note}`} className="border-b border-border/60 py-2.5 last:border-b-0">
                        <AgentRow agent={a} loaded={loaded} />
                    </li>
                ))}
            </ul>
            <div className="sidebar-extra flex items-center gap-2 border-t border-border px-5 py-3">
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
                <span className="sidebar-text text-13 font-medium whitespace-nowrap">{agent.name}</span>
                <span className="grow" />
                <span className={cn("sidebar-text text-[12px] whitespace-nowrap", agent.pct != null ? "font-medium text-primary" : "text-muted-foreground")}>
                    {loaded || agent.pct != null ? agent.note : "—"}
                </span>
            </div>
            {agent.pct != null ? <ThinBar pct={agent.pct} pending={agent.pending} live={!agent.over} tone={agent.over ? "attention" : "primary"} className="sidebar-extra mt-2" /> : null}
            {agent.detail ? (
                <div className={cn("sidebar-extra mt-1.5 text-[12px]", agent.tone === "risk" ? "text-risk-ink" : "text-muted-foreground")}>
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

/** Running, or ended so recently that its row still says so. */
function isLive(run) {
    return run?.status === "running" || (run?.finishedAt != null && Date.now() - run.finishedAt < DONE_FOR_MS);
}

/** The processing run in Redux as the snapshot `runRow` draws. */
function processingOf({ run, timeline }) {
    if (!run) return null;
    const { items, states, durations } = batchOf(run, timeline, run.status === "running");
    const inHand = items.filter((item) => item.state === "running");
    const count = (...wanted) => states.filter((state) => wanted.includes(state)).length;
    return {
        status: run.status,
        done: count("done", "failed", "skipped"),
        failed: count("failed"),
        total: states.length,
        working: inHand.length,
        atOnce: run.atOnce,
        startedAt: msOf(run.startedAt),
        finishedAt: msOf(run.finishedAt),
        durations,
        job: inHand.length
            ? [inHand[0].title, inHand[0].company, inHand.length > 1 ? `${inHand.length - 1} more` : null].filter(Boolean).join(" · ")
            : null,
    };
}

/** Keeps how long each job's Process and Match steps took, so "usually" is this machine's own time. */
function useLearnedTimes(active) {
    const learned = useRef(new Set());
    useEffect(() => {
        for (const { jobId, step, state, note, startedAt, finishedAt } of active) {
            // `track` already keeps the others. A note means the model was not asked.
            if (!["process", "match"].includes(step) || state !== "done" || note) continue;
            const key = `${jobId} ${step} ${finishedAt}`;
            const took = msOf(finishedAt) - msOf(startedAt);
            if (learned.current.has(key) || !(took > 0)) continue;
            learned.current.add(key);
            remember(STEP_KIND[step].kind, took);
        }
    }, [active]);
}

/** A batch run's row: live while it runs, a short "Done" after, else `idle`. */
function runRow(name, run, now, href, noun, idle) {
    if (run?.status === "running") {
        const left = timeLeft(run.durations, Math.ceil((run.total - run.done) / (run.atOnce ?? 1)));
        return {
            name,
            ok: true,
            href,
            note: `${run.done} of ${run.total || "…"}`,
            pct: run.total ? (run.done / run.total) * 100 : 0,
            pending: run.total ? (100 * run.working) / run.total : 0,
            detail: `${run.job ? `${run.job} · ` : ""}${clock(now - run.startedAt)} elapsed · ${left != null ? `~${clock(left)} left` : "timing…"}`,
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

    // A ref, not state: React's development double-mount fires the effect twice.
    const asked = useRef(false);

    useEffect(() => {
        if (asked.current) return;
        asked.current = true;
        getTierSettings()
            .then(({ models }) => {
                const where = models.generationHost === "localhost" ? "local" : models.generationHost;
                setLabel(`${models.generation} · ${where}`);
            })
            .catch(() => setLabel("AI tier offline"));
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

/** The active highlight is one element that glides to the current link, not a background per link. */
function Nav({ active }) {
    const { badges } = useSelector((state) => state.status);
    const navRef = useRef(null);
    const markRef = useRef(null);
    const placed = useRef(false);

    useLayoutEffect(() => {
        const mark = markRef.current;
        const link = navRef.current?.querySelector('[aria-current="page"]');
        if (!link) {
            mark.style.opacity = "0";
            return;
        }
        // The first placement jumps; only later moves glide.
        if (!placed.current) mark.style.transition = "none";
        mark.style.transform = `translateY(${link.offsetTop}px)`;
        mark.style.height = `${link.offsetHeight}px`;
        mark.style.opacity = "1";
        if (!placed.current) {
            void mark.offsetHeight;
            mark.style.transition = "";
            placed.current = true;
        }
    }, [active]);

    return (
        <nav ref={navRef} className="relative px-2.5 py-2">
            <span
                ref={markRef}
                aria-hidden="true"
                className="sidebar-mark pointer-events-none absolute inset-x-2.5 top-0 rounded-md opacity-0"
            />
            {NAV.map((item, i) => {
                const Icon = ICON[item.icon];
                const isActive = active === item.href;
                const badge = item.badgeKey ? badges[item.badgeKey] : null;
                const startsGroup = item.group && item.group !== NAV[i - 1]?.group;
                return (
                    <Fragment key={item.href}>
                        {startsGroup ? (
                            <p className="mx-3 mt-3 mb-1.5 border-t border-border pt-3 text-[12px] font-medium tracking-wide whitespace-nowrap text-muted-foreground uppercase">
                                <span className="sidebar-text">{NAV_GROUP_LABEL[item.group]}</span>
                            </p>
                        ) : null}
                        <Link
                            href={item.href}
                            title={item.label}
                            aria-current={isActive ? "page" : undefined}
                            className={cn(
                                "relative flex items-center gap-3 rounded-md border border-transparent px-3 py-[10px] text-[14px] whitespace-nowrap transition",
                                isActive
                                    ? "font-medium text-nav-active-foreground"
                                    : "text-muted-foreground hover:border-nav-hover-rule hover:bg-nav-hover hover:text-foreground hover:shadow-[inset_0_1px_0_var(--sheen)]"
                            )}
                        >
                            <span className="relative shrink-0">
                                <Icon className={cn("size-[17px]", isActive && "text-nav-active-icon")} />
                                {/* The count has no room in the rail: a dot on the icon instead. */}
                                {badge ? (
                                    <span
                                        className={cn(
                                            "sidebar-dot absolute -top-1 -right-1 size-2 rounded-full",
                                            item.badgeKey === "pending" ? "bg-attention-gloss" : "bg-primary"
                                        )}
                                    />
                                ) : null}
                            </span>
                            <span className="sidebar-text grow">{item.label}</span>
                            {badge ? (
                                <span
                                    className={cn(
                                        "sidebar-text grid h-5 min-w-5 place-items-center rounded-pill px-1.5 text-[12px] font-semibold",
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
                                "flex shrink-0 items-center gap-2 rounded-pill border px-3 py-2 text-13 whitespace-nowrap transition",
                                // No room for a heading in one scrolling row: a hairline divider instead.
                                startsGroup &&
                                    "relative ml-3 before:absolute before:inset-y-1.5 before:-left-2.5 before:w-px before:bg-border",
                                isActive
                                    ? "bg-nav-active font-medium text-nav-active-foreground"
                                    : "border-transparent text-muted-foreground hover:border-nav-hover-rule hover:bg-nav-hover hover:text-foreground hover:shadow-[inset_0_1px_0_var(--sheen)]"
                            )}
                        >
                            <Icon className={cn("size-[15px] shrink-0", isActive && "text-nav-active-icon")} />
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
