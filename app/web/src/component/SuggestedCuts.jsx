"use client";

import { useState } from "react";
import { Scissors } from "lucide-react";

import { ApiError, applyCuts, suggestCuts } from "@/services";
import { Button } from "@/component/ui/button";
import { Checkbox } from "@/component/ui/checkbox";
import { TimedBar } from "@/component/Progress";
import { track, useActivity } from "@/lib/progress";

/**
 * For a resume over its page target: the bullets least related to the job, offered as
 * cuts. None is ticked for you, and a bullet carrying a keyword you chose never appears.
 */
export function SuggestedCuts({ jobId, onCut }) {
    const [offered, setOffered] = useState(null);
    const [chosen, setChosen] = useState(() => new Set());
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const activity = useActivity(`cuts:${jobId}`);

    async function suggest() {
        setBusy(true);
        setError(null);
        try {
            setOffered(
                await track(`cuts:${jobId}`, () => suggestCuts(jobId), {
                    kind: "cuts",
                    label: "Suggest cuts",
                    fallbackMs: 20_000,
                })
            );
            setChosen(new Set());
        } catch (failure) {
            setError(failure instanceof ApiError ? failure.message : "Could not rank the bullets.");
        } finally {
            setBusy(false);
        }
    }

    async function cut() {
        setBusy(true);
        setError(null);
        try {
            onCut(await applyCuts(jobId, [...chosen]));
            setOffered(null);
        } catch (failure) {
            setError(failure instanceof ApiError ? failure.message : "Could not remove those bullets.");
        } finally {
            setBusy(false);
        }
    }

    function toggle(line, on) {
        setChosen((current) => {
            const next = new Set(current);
            if (on) next.add(line);
            else next.delete(line);
            return next;
        });
    }

    if (offered === null) {
        return (
            <div className="mt-1 flex flex-wrap items-center gap-3">
                <Button size="sm" variant="outline" onClick={suggest} disabled={busy}>
                    <Scissors />
                    {busy ? "Ranking bullets…" : "Suggest cuts"}
                </Button>
                {error ? <span className="text-[12.5px] text-risk-ink">{error}</span> : null}
                {busy && activity?.status === "running" ? (
                    <TimedBar activity={activity} doing="Ranking" done="Ranked" className="basis-full" />
                ) : null}
            </div>
        );
    }

    return (
        <div className="mt-1 flex flex-col gap-2.5">
            {offered.length ? (
                <>
                    <p className="text-[12.5px] text-muted-foreground">
                        Least related to this job first. Tick the ones to drop; nothing is removed until you do.
                    </p>
                    <ul className="flex flex-col gap-2">
                        {offered.map((row) => (
                            <li key={row.line} className="flex items-start gap-2.5 text-[13px] leading-snug">
                                <Checkbox
                                    className="mt-0.5"
                                    checked={chosen.has(row.line)}
                                    onCheckedChange={(on) => toggle(row.line, on)}
                                    aria-label={`Cut: ${row.text}`}
                                />
                                <span className="grow">{row.text}</span>
                                <span className="shrink-0 tabular-nums text-[11.5px] text-muted-foreground">
                                    {Math.round(row.relevance * 100)}% related
                                </span>
                            </li>
                        ))}
                    </ul>
                    <div className="flex flex-wrap items-center gap-3">
                        <Button size="sm" onClick={cut} disabled={busy || chosen.size === 0}>
                            <Scissors />
                            {busy ? "Removing…" : `Remove ${chosen.size || ""} bullet${chosen.size === 1 ? "" : "s"}`}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setOffered(null)} disabled={busy}>
                            Cancel
                        </Button>
                        {error ? <span className="text-[12.5px] text-risk-ink">{error}</span> : null}
                    </div>
                </>
            ) : (
                <p className="text-[12.5px] text-muted-foreground">
                    No bullet can be offered: every one carries a keyword you chose, or the job has no requirements to
                    rank against.
                </p>
            )}
        </div>
    );
}
