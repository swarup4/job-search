"use client";

import { useEffect, useState } from "react";

import { ApiError, getSubmittedRecord, setApplicationStatus } from "@/services";
import { StatusChip } from "@/component/StatusChip";
import { Button } from "@/component/ui/button";
import { Dialog, DialogBody, DialogFooter } from "@/component/ui/dialog";
import { Field, Input, Select, Textarea } from "@/component/ui/field";
import { toast } from "@/component/ui/toast";

/** Every status a submitted application can move to, in the order they usually happen. */
export const OUTCOMES = [
    { value: "viewed", label: "Viewed" },
    { value: "screening", label: "Screening" },
    { value: "interview", label: "Interview" },
    { value: "offer", label: "Offer" },
    { value: "rejected", label: "Rejected" },
    { value: "withdrawn", label: "Withdrawn" },
    { value: "no_response", label: "No response" },
];

export const STATUS_LABEL = {
    applied: "Applied",
    ...Object.fromEntries(OUTCOMES.map((outcome) => [outcome.value, outcome.label])),
};

export function OutcomeChip({ status }) {
    return <StatusChip status={STATUS_LABEL[status] ?? status} variant={status} />;
}

/** Record where a submitted application stands now: a status, and optionally a round and a note. */
export function StageDialog({ row, open, onClose, onSaved }) {
    const [status, setStatus] = useState(row.status === "applied" ? "screening" : row.status);
    const [round, setRound] = useState("");
    const [note, setNote] = useState("");
    const [saving, setSaving] = useState(false);

    async function save(event) {
        event.preventDefault();
        setSaving(true);
        try {
            await setApplicationStatus(row.id, status, {
                note: note.trim() || undefined,
                round: status === "interview" && round ? Number(round) : undefined,
            });
            toast.success(`${row.title}: ${STATUS_LABEL[status]}.`);
            onSaved();
            onClose();
        } catch (failure) {
            toast.error(failure instanceof ApiError ? failure.message : "Could not update the application.");
        } finally {
            setSaving(false);
        }
    }

    return (
        <Dialog open={open} onClose={onClose} title="Update application" description={`${row.title} · ${row.company}`}>
            <form onSubmit={save}>
                <DialogBody className="flex flex-col gap-4">
                    <Field label="Where it stands">
                        <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                            {OUTCOMES.map((outcome) => (
                                <option key={outcome.value} value={outcome.value}>
                                    {outcome.label}
                                </option>
                            ))}
                        </Select>
                    </Field>
                    {status === "interview" ? (
                        <Field label="Round" hint="Optional. Which interview this is.">
                            <Input
                                type="number"
                                min={1}
                                max={20}
                                value={round}
                                onChange={(e) => setRound(e.target.value)}
                                placeholder="e.g. 2"
                            />
                        </Field>
                    ) : null}
                    <Field label="Note" hint="Optional. Kept in the application's history.">
                        <Textarea
                            maxLength={500}
                            value={note}
                            onChange={(e) => setNote(e.target.value)}
                            placeholder="e.g. System design with the platform team"
                        />
                    </Field>
                </DialogBody>
                <DialogFooter>
                    <Button type="button" variant="ghost" onClick={onClose}>
                        Cancel
                    </Button>
                    <Button type="submit" disabled={saving}>
                        {saving ? "Saving…" : "Save"}
                    </Button>
                </DialogFooter>
            </form>
        </Dialog>
    );
}

/** The application's moves, oldest first. */
export function HistoryList({ history }) {
    if (!history?.length) {
        return <p className="text-[12.5px] text-muted-foreground">No moves recorded yet.</p>;
    }
    return (
        <ol className="flex flex-col gap-2.5">
            {history.map((entry, i) => (
                <li key={`${entry.at}-${i}`} className="flex flex-wrap items-start gap-x-3 gap-y-1">
                    <span className="w-[92px] shrink-0 text-[12px] text-muted-foreground">
                        {new Date(entry.at).toLocaleDateString(undefined, { dateStyle: "medium" })}
                    </span>
                    <OutcomeChip status={entry.status} />
                    {entry.round ? (
                        <span className="text-[12.5px] text-muted-foreground">round {entry.round}</span>
                    ) : null}
                    {entry.note ? <span className="min-w-0 grow text-[13px]">{entry.note}</span> : null}
                </li>
            ))}
        </ol>
    );
}

/** The resume and posting as they were when the user confirmed they submitted. */
export function SubmittedDialog({ row, open, onClose }) {
    const [record, setRecord] = useState(null);
    const [error, setError] = useState(null);
    const [tab, setTab] = useState("resume");

    useEffect(() => {
        if (!open || record) return;
        getSubmittedRecord(row.id)
            .then(setRecord)
            .catch((failure) =>
                setError(failure instanceof ApiError ? failure.message : "Could not load what was sent.")
            );
    }, [open, record, row.id]);

    const text = tab === "resume" ? record?.resumeTex : record?.postingText;

    return (
        <Dialog
            open={open}
            onClose={onClose}
            title="What you sent"
            description={
                record?.submittedAt
                    ? `Submitted ${new Date(record.submittedAt).toLocaleDateString(undefined, { dateStyle: "medium" })}${
                          record.resumeVersion ? ` · resume version ${record.resumeVersion}` : ""
                      }`
                    : `${row.title} · ${row.company}`
            }
            className="w-[min(860px,calc(100vw-32px))]"
        >
            <DialogBody className="flex flex-col gap-3">
                <div className="flex gap-2">
                    {[
                        { key: "resume", label: "Resume (.tex)" },
                        { key: "posting", label: "Posting" },
                    ].map((option) => (
                        <button
                            key={option.key}
                            type="button"
                            aria-pressed={tab === option.key}
                            onClick={() => setTab(option.key)}
                            className={
                                tab === option.key
                                    ? "rounded-sm bg-primary px-3 py-1.5 text-[13px] text-primary-foreground"
                                    : "rounded-sm bg-secondary px-3 py-1.5 text-[13px] text-muted-foreground hover:text-foreground"
                            }
                        >
                            {option.label}
                        </button>
                    ))}
                </div>
                {error ? <p className="text-[12.5px] text-risk-ink">{error}</p> : null}
                {!record && !error ? <p className="text-[12.5px] text-muted-foreground">Loading…</p> : null}
                {record ? (
                    text ? (
                        <pre className="max-h-[55vh] overflow-auto whitespace-pre-wrap rounded-sm bg-well p-4 font-mono text-[12px] leading-relaxed">
                            {text}
                        </pre>
                    ) : (
                        <p className="text-[12.5px] text-muted-foreground">
                            {tab === "resume"
                                ? "No tailored resume was stored for this job when you submitted."
                                : "No posting text was stored for this job when you submitted."}
                        </p>
                    )
                ) : null}
            </DialogBody>
        </Dialog>
    );
}
