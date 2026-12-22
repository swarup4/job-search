"use client";

import { AlertTriangle, Check, Minus, Square } from "lucide-react";

import { Panel } from "@/component/ui/panel";
import { Button } from "@/component/ui/button";
import { useNow } from "@/hooks/useRun";
import { cn } from "@/util/helper";
import { clock, roughly, timeLeft } from "@/lib/progress";

// Past this many items a segment each is too thin to see, so the bar fills instead.
const MAX_SEGMENTS = 40;
// Past this many, the job list would push the page down; the bar alone says enough.
const MAX_LISTED = 10;

const LEGEND = [
    ["Done", "bg-primary"],
    ["Running", "bg-primary/60 progress-live"],
    ["Failed", "bg-risk-solid"],
    ["Skipped / stopped", "bg-attention-solid"],
    ["Waiting", "bg-secondary"],
];

const SEGMENT = {
    done: "bg-primary",
    failed: "bg-risk-solid",
    skipped: "bg-attention-solid",
    running: "bg-primary/60 progress-live",
    waiting: "bg-secondary",
};

/** One segment per item, or a filled bar for long runs. `states` is one entry per item. */
export function SegmentBar({ states, className }) {
    const count = (state) => states.filter((s) => s === state).length;
    const label = `${states.length} items: ${count("done")} done, ${count("failed")} failed, ${count("running")} running, ${count("waiting")} waiting`;

    if (states.length <= MAX_SEGMENTS)
        return (
            <div
                role="img"
                aria-label={label}
                className={cn("grid h-2.5 gap-1", className)}
                style={{ gridTemplateColumns: `repeat(${Math.max(states.length, 1)}, minmax(0, 1fr))` }}
            >
                {states.map((state, i) => (
                    <div key={i} className={cn("rounded-[2px] first:rounded-l-full last:rounded-r-full", SEGMENT[state])} />
                ))}
            </div>
        );

    const share = (state) => `${(count(state) / states.length) * 100}%`;
    return (
        <div role="img" aria-label={label} className={cn("flex h-2.5 overflow-hidden rounded-full bg-secondary", className)}>
            <div className="bg-primary" style={{ width: share("done") }} />
            <div className="bg-attention-solid" style={{ width: share("skipped") }} />
            <div className="bg-risk-solid" style={{ width: share("failed") }} />
            <div className="progress-live min-w-1.5 bg-primary/60" style={{ width: share("running") }} />
        </div>
    );
}

const width = (pct) => `${Math.min(100, Math.max(0, pct))}%`;

/**
 * A thin bar: the sidebar's Agents rows and Discovery's Last run card. `pending` is a
 * striped part after the solid one, for the item still in hand.
 */
export function ThinBar({ pct, pending = 0, live = true, tone = "primary", className }) {
    return (
        <div className={cn("flex h-1.5 overflow-hidden rounded-full bg-secondary", className)}>
            <div
                className={cn(
                    "h-full transition-[width] duration-500",
                    tone === "risk" ? "bg-risk-solid" : tone === "attention" ? "bg-attention-solid" : "bg-primary",
                    live && !pending && "progress-live",
                    !pending && "rounded-full"
                )}
                style={{ width: width(pct) }}
            />
            {pending ? (
                <div className="progress-live h-full rounded-r-full bg-primary/60 transition-[width] duration-500" style={{ width: width(pending) }} />
            ) : null}
        </div>
    );
}

/**
 * Pattern A: a run over many items. `states` gives each item's state; `durations` the
 * time of each finished one, for the time-left estimate. `items` (`{ id, state, title,
 * company, startedAt, finishedAt }`) lists the jobs under the bar, for short runs.
 */
export function BatchBar({
    icon: Icon,
    noun,
    title,
    states,
    items = [],
    now,
    startedAt,
    finishedAt,
    status,
    durations = [],
    // Jobs the run works on side by side: the time left shrinks by that much.
    atOnce = 1,
    note,
    onStop,
    stopping,
    error,
    onCheckAgain,
    children,
    className,
}) {
    const running = status === "running";
    const tick = useNow(running);
    const total = states.length;
    const done = states.filter((s) => s !== "waiting" && s !== "running").length;
    const failed = states.filter((s) => s === "failed").length;
    const elapsed = startedAt ? (finishedAt ?? tick) - startedAt : null;
    const left = running ? timeLeft(durations, Math.ceil((total - done) / atOnce)) : null;

    let heading = `${title} · ${done} of ${total || "…"}`;
    if (status === "done") heading = `Done · ${done - failed} ${noun} processed${elapsed != null ? ` in ${clock(elapsed)}` : ""}`;
    if (status === "stopped") heading = `Stopped · ${done - failed} of ${total} ${noun} processed`;
    if (status === "failed") heading = `${title} stopped after ${done} of ${total}`;

    return (
        <Panel className={cn("flex flex-col gap-3 px-5 py-4", className)}>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                {Icon ? (
                    <span className="grid size-11 shrink-0 place-items-center rounded-lg border border-primary/20 bg-primary-tint text-primary">
                        <Icon className="size-5" />
                    </span>
                ) : null}
                <div className="min-w-0 grow">
                    <div className="text-[15px] font-semibold">{heading}</div>
                    {running && now ? <div className="truncate text-13 text-muted-foreground">Now: {now}</div> : null}
                    {failed && !running ? (
                        <div className="text-13 text-risk-ink">{failed} could not be read</div>
                    ) : null}
                </div>
                {elapsed != null ? (
                    <div className="text-right text-13 text-muted-foreground">
                        <div>
                            <span className="font-mono text-foreground">{clock(elapsed)}</span> {running ? "elapsed" : "total"}
                        </div>
                        {running ? (
                            <div className="font-medium text-primary">{left != null ? `${roughly(left)} left` : "timing the first one…"}</div>
                        ) : null}
                    </div>
                ) : null}
                {running && onStop ? (
                    <Button variant="outline" onClick={onStop} disabled={stopping}>
                        <Square />
                        {stopping ? "Stopping…" : "Stop after this one"}
                    </Button>
                ) : null}
            </div>
            <SegmentBar states={states} />
            <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[12.5px] text-muted-foreground">
                {LEGEND.map(([label, swatch]) => (
                    <li key={label} className="flex items-center gap-1.5">
                        <span className={cn("size-2.5 rounded-[3px]", swatch)} />
                        {label}
                    </li>
                ))}
            </ul>
            {items.length && items.length <= MAX_LISTED ? <JobList items={items} tick={tick} /> : null}
            {note ? <div className="text-[12.5px] text-muted-foreground">{note}</div> : null}
            {error ? (
                <div className="flex items-center gap-1.5 text-[12.5px] text-risk-ink">
                    <AlertTriangle className="size-[13px]" />
                    {error}
                    {onCheckAgain ? (
                        <button type="button" className="underline" onClick={onCheckAgain}>
                            Check again
                        </button>
                    ) : null}
                </div>
            ) : null}
            {children}
        </Panel>
    );
}

const MARK = {
    done: "bg-primary text-primary-foreground",
    running: "progress-pulse border-2 border-primary bg-primary-tint text-accent-foreground",
    failed: "bg-risk text-risk-ink",
    skipped: "bg-attention text-attention-ink",
    waiting: "bg-secondary text-muted-foreground",
};

/** The run's jobs, one row each: a tick once done, its number until then. */
function JobList({ items, tick }) {
    return (
        <ol className="border-t border-border">
            {items.map((item, i) => {
                let time = null;
                if (item.state === "skipped") time = "skipped";
                else if (item.startedAt && item.finishedAt) time = clock(item.finishedAt - item.startedAt);
                else if (item.state === "running" && item.startedAt) time = `${clock(tick - item.startedAt)}…`;
                return (
                    <li key={item.id} className="flex items-center gap-3 border-b border-border py-2.5 last:border-b-0">
                        <span className={cn("grid size-7 shrink-0 place-items-center rounded-full text-[12px] font-semibold", MARK[item.state])}>
                            {item.state === "done" ? (
                                <Check className="size-3.5" strokeWidth={3} />
                            ) : item.state === "failed" ? (
                                "!"
                            ) : item.state === "skipped" ? (
                                <Minus className="size-3.5" />
                            ) : (
                                i + 1
                            )}
                        </span>
                        <span className="min-w-0 grow truncate text-[14px]">
                            {item.title ? (
                                <span className="font-semibold">{item.title}</span>
                            ) : (
                                <span className="text-muted-foreground">Job {i + 1}</span>
                            )}
                            {item.company ? <span className="text-muted-foreground"> · {item.company}</span> : null}
                        </span>
                        {time ? (
                            <span className={cn("font-mono text-[12.5px]", item.state === "failed" ? "text-risk-ink" : "text-muted-foreground")}>
                                {time}
                            </span>
                        ) : null}
                    </li>
                );
            })}
        </ol>
    );
}

/**
 * Pattern B: one job's steps in order. Each step is
 * `{ key, label, what, model, state: done | running | waiting | failed, ms, startedAt }`;
 * a running step has `startedAt` and no `ms`, and counts up.
 */
export function StepTracker({ title, steps, startedAt, finishedAt, running, footer, className }) {
    const tick = useNow(running);
    const at = steps.findIndex((step) => step.state === "running");
    const elapsed = startedAt ? (finishedAt ?? tick) - startedAt : null;

    return (
        <Panel className={cn("flex flex-col gap-4 border-primary/40 px-5 py-4", className)}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div className="text-[15px] font-semibold">{title}</div>
                <div className="text-13 text-muted-foreground">
                    {running && at >= 0 ? `Step ${at + 1} of ${steps.length} · ` : ""}
                    {elapsed != null ? (
                        <>
                            <span className="font-mono text-foreground">{clock(elapsed)}</span> {running ? "so far" : "total"}
                        </>
                    ) : null}
                </div>
            </div>
            <ol className="grid gap-4" style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}>
                {steps.map((step, i) => (
                    <li key={step.key} className="flex min-w-0 flex-col gap-1.5">
                        <div className="flex items-center">
                            <span
                                className={cn(
                                    "grid size-7 shrink-0 place-items-center rounded-full text-[12px] font-semibold",
                                    step.state === "done" && "bg-primary text-primary-foreground",
                                    step.state === "running" && "progress-pulse border-2 border-primary bg-primary-tint text-accent-foreground",
                                    step.state === "failed" && "bg-risk text-risk-ink",
                                    step.state === "waiting" && "bg-secondary text-muted-foreground"
                                )}
                            >
                                {step.state === "done" ? <Check className="size-3.5" /> : step.state === "failed" ? "!" : i + 1}
                            </span>
                            {i < steps.length - 1 ? (
                                <span className={cn("mx-2 h-[3px] grow rounded-full", step.state === "done" ? "bg-primary" : "bg-secondary")} />
                            ) : null}
                        </div>
                        <div className="text-[14px] font-medium">{step.label}</div>
                        <div className="text-[12.5px] leading-snug text-muted-foreground">{step.what}</div>
                        <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[12.5px]">
                                {step.ms != null ? clock(step.ms) : step.startedAt ? `${clock(tick - step.startedAt)}…` : "—"}
                            </span>
                            {step.model ? (
                                <span className="rounded-full bg-info-solid/10 px-2 py-px text-[12px] font-medium text-info-ink">model</span>
                            ) : null}
                        </div>
                        {step.error ? <div className="line-clamp-3 text-[12px] leading-snug text-risk-ink">{step.error}</div> : null}
                    </li>
                ))}
            </ol>
            {footer ? <div className="rounded-sm bg-well px-3.5 py-2.5 text-[12.5px] text-muted-foreground">{footer}</div> : null}
        </Panel>
    );
}

/**
 * Pattern C: one long call with no progress events, from `track()`. Fills toward the
 * usual time for this call; past it, says so instead of stalling near full.
 */
export function TimedBar({ activity, doing, done, className }) {
    const running = activity?.status === "running";
    const tick = useNow(running);
    if (!activity) return null;

    const elapsed = (activity.finishedAt ?? tick) - activity.startedAt;
    const over = running && elapsed > activity.expectedMs;
    const basis = activity.runs ? `from your last ${activity.runs} run${activity.runs === 1 ? "" : "s"}` : "first run — a rough guess";

    if (activity.status === "failed")
        return (
            <div className={cn("flex flex-col gap-1.5", className)}>
                <ThinBar pct={Math.min(95, (elapsed / activity.expectedMs) * 100)} live={false} tone="risk" />
                <div className="text-[12.5px] text-risk-ink">
                    Stopped at <span className="font-mono">{clock(elapsed)}</span> · {activity.error}
                </div>
            </div>
        );

    if (activity.status === "done")
        return (
            <div className={cn("flex flex-col gap-1.5", className)}>
                <ThinBar pct={100} live={false} />
                <div className="text-[12.5px] text-muted-foreground">
                    {done} · took <span className="font-mono text-foreground">{clock(elapsed)}</span>
                </div>
            </div>
        );

    return (
        <div className={cn("flex flex-col gap-1.5", className)}>
            {over ? (
                <div className="relative h-1.5 overflow-hidden rounded-full bg-attention">
                    <div className="progress-sweep absolute inset-y-0 left-0 w-2/5 rounded-full bg-attention-solid" />
                </div>
            ) : (
                <ThinBar pct={Math.min(95, (elapsed / activity.expectedMs) * 100)} />
            )}
            <div className="flex flex-wrap justify-between gap-x-3 text-[12.5px] text-muted-foreground">
                <span>
                    {doing} <span className="font-mono text-foreground">{clock(elapsed)}</span>
                    {over ? ` · usually ${clock(activity.expectedMs)}` : ` of about ${clock(activity.expectedMs)}`}
                </span>
                <span className={over ? "text-attention-ink" : undefined}>{over ? "Slower than usual" : basis}</span>
            </div>
        </div>
    );
}
