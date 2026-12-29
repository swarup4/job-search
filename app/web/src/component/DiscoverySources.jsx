"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, Play, RefreshCw, Sparkles } from "lucide-react";

import { useDiscovery } from "@/component/DiscoveryContext";
import { Badge } from "@/component/ui/badge";
import { Panel, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { Button } from "@/component/ui/button";
import { Input } from "@/component/ui/field";
import { Toggle } from "@/component/ui/toggle";
import { Tooltip } from "@/component/ui/tooltip";
import { ROUTES } from "@/routes";
import { describeResult, isCaptureOnly, isFailing } from "@/util/company";
import { cn } from "@/util/helper";

/**
 * The Sources rail on Settings: every registered career source with its last result
 * and an on/off switch, and the button that starts a run. State and polling live in
 * `DiscoveryProvider`, shared with the Last run panel.
 */
export function DiscoverySources() {
    const {
        sources, run, running, error, starting, watching, start, checkAgain, setEnabled, openSearch, setOpenSearch,
    } = useDiscovery();

    const live = new Map((running ? run.results : []).map((result) => [result.name, result]));
    const enabled = sources?.filter((source) => source.enabled).length ?? 0;
    const failing = (sources ?? []).filter(isFailing);
    // Empty is "every new job"; anything else must be a whole number from 1 to 500.
    const [limit, setLimit] = useState("");
    const limitValue = limit.trim() ? Number(limit) : null;
    const limitOk = limitValue === null || (Number.isInteger(limitValue) && limitValue >= 1 && limitValue <= 500);

    return (
        <Panel>
            <PanelHeader>
                <PanelTitle>Sources</PanelTitle>
                <span className="grow" />
                <Button
                    size="sm"
                    className="shrink-0"
                    onClick={() => start(limitValue)}
                    disabled={running || starting || !enabled || !limitOk}
                >
                    {running ? <RefreshCw className="animate-spin" /> : <Play />}
                    {running ? "Running…" : "Run discovery"}
                </Button>
            </PanelHeader>

            {/* Its own row: the rail is too narrow for the title, this and the button. */}
            <label className="flex items-center gap-2 border-b border-border px-5 py-2.5 text-[12.5px] text-muted-foreground">
                <span className="whitespace-nowrap">Stop after</span>
                <Input
                    type="number"
                    min={1}
                    max={500}
                    inputMode="numeric"
                    placeholder="all"
                    value={limit}
                    onChange={(event) => setLimit(event.target.value)}
                    invalid={!limitOk}
                    disabled={running}
                    aria-label="Most new jobs to store"
                    className="h-8 w-[76px] shrink-0 px-2 text-13"
                />
                <span className="whitespace-nowrap">new jobs</span>
                {limitOk ? null : (
                    <span className="ml-auto text-right text-[12px] text-risk-ink">a whole number, 1–500</span>
                )}
            </label>

            <div className="flex items-center gap-3 border-b border-border px-5 py-3">
                <p className="grow text-[12.5px] leading-relaxed text-muted-foreground">
                    Too few results? The agent tries other titles these companies use, up to 4 searches,
                    until it finds {limitOk && limitValue ? limitValue : 10} new jobs.
                </p>
                <Button
                    size="sm"
                    variant="outline"
                    className="shrink-0"
                    onClick={() => start(limitValue, { agent: true })}
                    disabled={running || starting || !enabled || !limitOk}
                >
                    <Sparkles />
                    Agent search
                </Button>
            </div>

            <div className="flex items-center gap-3 border-b border-border px-5 py-3">
                <div className="grow">
                    <p className="text-[14px]">Open search</p>
                    <p className="mt-0.5 text-[12.5px] leading-relaxed text-muted-foreground">
                        Also search companies outside your list that hire in your locations on Workday and
                        Greenhouse. Your companies come first, then up to 50 new jobs from the others. About
                        once a month it looks for new companies first, which can take about 15 minutes.
                    </p>
                </div>
                <Toggle
                    on={openSearch}
                    disabled={running}
                    label="Open search"
                    onChange={setOpenSearch}
                />
            </div>

            <p className="border-b border-border px-5 py-3 text-[12.5px] text-muted-foreground">
                {summary(sources, enabled, run)}{" "}
                <Link href={ROUTES.companies} className="underline hover:text-foreground">
                    Manage companies
                </Link>
            </p>

            {failing.length ? (
                <p className="flex items-start gap-1.5 border-b border-border px-5 py-3 text-[12.5px] text-attention-ink">
                    <AlertTriangle className="mt-0.5 size-[13px] shrink-0" />
                    <span>Failing: {failing.map((source) => source.name).join(", ")}</span>
                </p>
            ) : null}

            {error ? (
                <div className="flex items-start gap-1.5 border-b border-border px-5 py-3 text-[12px] text-risk-ink">
                    <AlertTriangle className="mt-0.5 size-[12px] shrink-0" />
                    <span className="grow">{error}</span>
                    {running && !watching ? (
                        <button type="button" className="shrink-0 underline" onClick={checkAgain}>
                            Check again
                        </button>
                    ) : null}
                </div>
            ) : null}

            <div className="max-h-[420px] overflow-y-auto">
                {(sources ?? []).map((source, i) => (
                    <div
                        key={source.id}
                        className={cn(
                            "flex items-center gap-3 px-5 py-3",
                            i < sources.length - 1 && "border-b border-border"
                        )}
                    >
                        <div className="min-w-0 grow">
                            <div className="flex items-center gap-2">
                                <p className={cn("truncate text-[14px]", !source.enabled && "text-muted-foreground")}>
                                    {source.name}
                                </p>
                                {isFailing(source) ? (
                                    <Badge variant="attention">failed {source.failedRuns} runs</Badge>
                                ) : null}
                            </div>
                            {/* The notes, or the last error, say why — shown only when there are some. */}
                            <Detail note={source.notes ?? source.lastResult?.error}>
                                <p className="mt-0.5 truncate text-[12px] text-muted-foreground">
                                    {describe(source, live, running)}
                                </p>
                            </Detail>
                            {source.enabled && source.lastRunAt && !live.has(source.name) ? (
                                <p className="mt-0.5 text-[12px] text-muted-foreground">
                                    {ago(source.lastRunAt)}
                                </p>
                            ) : null}
                        </div>
                        {/* A run reads its list when it starts, so a switch flipped mid-run
                            would look like it did something it cannot. */}
                        <Toggle
                            on={source.enabled}
                            disabled={running || isCaptureOnly(source)}
                            label={`${source.enabled ? "Disable" : "Enable"} ${source.name}`}
                            onChange={(value) => setEnabled(source, value)}
                        />
                    </div>
                ))}
            </div>
        </Panel>
    );
}

function summary(sources, enabled, run) {
    if (!sources) return "reading the career sources…";
    if (!sources.length) return "No companies registered yet. Seed them with server/seed_career_sources.py.";

    const base = `${enabled} of ${sources.length} companies enabled`;
    if (!run) return base;
    const cap = run.limit ? ` · up to ${run.limit} new` : "";
    if (run.status === "running") return `${base} · ${run.results.length} of ${run.companies} done${cap}`;
    if (run.status === "failed") return `${base} · last run stopped: ${run.error}`;

    const found = run.results.reduce((total, result) => total + result.new, 0);
    return `${base} · last run found ${found} new job${found === 1 ? "" : "s"}${run.limit ? ` (limit ${run.limit})` : ""}`;
}

function describe(source, live, running) {
    if (isCaptureOnly(source)) return "Capture only: save its jobs with the extension";
    if (!source.enabled) return source.notes ? `disabled — ${source.notes}` : "disabled";

    const result = live.get(source.name) ?? (running ? null : source.lastResult);
    if (!result && running) return "waiting…";
    return describeResult(result);
}

function ago(timestamp) {
    const minutes = Math.round((Date.now() - new Date(timestamp).getTime()) / 60000);
    if (minutes < 1) return "run just now";
    if (minutes < 60) return `run ${minutes} min ago`;
    if (minutes < 60 * 24) return `run ${Math.round(minutes / 60)} h ago`;
    return `run ${new Date(timestamp).toLocaleDateString(undefined, { dateStyle: "medium" })}`;
}

function Detail({ note, children }) {
    return note ? <Tooltip content={note} focusable>{children}</Tooltip> : children;
}
