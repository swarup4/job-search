"use client";

import { useState } from "react";
import { Copy, RefreshCw, Sparkles } from "lucide-react";

import { ApiError, resolveFollowUp } from "@/services";
import { Button } from "@/component/ui/button";
import { toast } from "@/component/ui/toast";
import { useRun } from "@/hooks/useRun";

/** Starts the follow-up agent over every overdue application. It drafts; it cannot send. */
export function DraftFollowUps({ due, onFinished }) {
    const { run, running, error, start } = useRun("followup", {
        onFinished: ({ status, error: failure, drafted }) => {
            if (status === "failed") toast.error(failure ?? "Drafting follow-ups stopped.");
            else toast.success(`${drafted} follow-up${drafted === 1 ? "" : "s"} drafted for you to review.`);
            onFinished();
        },
    });
    const undrafted = running ? [] : (run?.results ?? []).filter((result) => result.outcome !== "drafted");

    if (!due && !run && !error) return null;
    return (
        <div className="flex flex-col items-end gap-1.5">
            {due || running ? (
                <Button size="sm" variant="outline" onClick={() => start()} disabled={running}>
                    {running ? <RefreshCw className="animate-spin" /> : <Sparkles />}
                    {running
                        ? `Drafting… ${run.results.length} of ${run.total}`
                        : `Draft ${due} follow-up${due === 1 ? "" : "s"}`}
                </Button>
            ) : null}
            {error ? <p className="text-[12px] text-risk-ink">{error}</p> : null}
            {undrafted.map((result) => (
                <p key={result.applicationId} className="text-[12px] text-muted-foreground">
                    {result.title} at {result.company}: no draft. {result.reason}
                </p>
            ))}
        </div>
    );
}

/** One drafted message, for you to copy and send from your own mail. */
export function FollowUpDraft({ row, onResolved }) {
    const [saving, setSaving] = useState(false);
    const draft = row.followUpDraft;

    async function copy() {
        try {
            await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`);
            toast.success("Message copied.");
        } catch {
            toast.error("Could not copy to the clipboard.");
        }
    }

    async function resolve(sent) {
        setSaving(true);
        try {
            await resolveFollowUp(row.id, sent);
            toast.success(sent ? "Marked as sent. Next nudge in 7 days." : "Draft discarded. Next nudge in 7 days.");
            onResolved();
        } catch (failure) {
            toast.error(failure instanceof ApiError ? failure.message : "Could not update the follow-up.");
        } finally {
            setSaving(false);
        }
    }

    return (
        <div>
            <p className="text-[12px] text-muted-foreground">
                Drafted follow-up. Check it, then send it yourself.{draft.reason ? ` Why: ${draft.reason}` : ""}
            </p>
            <p className="mt-2 text-[13.5px] font-medium">{draft.subject}</p>
            <p className="mt-1.5 max-w-[720px] whitespace-pre-line text-13 leading-relaxed">{draft.body}</p>
            <div className="mt-3 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={copy}>
                    <Copy />
                    Copy
                </Button>
                <Button size="sm" onClick={() => resolve(true)} disabled={saving}>
                    I sent it
                </Button>
                <Button size="sm" variant="ghost" onClick={() => resolve(false)} disabled={saving}>
                    Discard
                </Button>
            </div>
        </div>
    );
}
