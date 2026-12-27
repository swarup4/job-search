"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, ExternalLink, Plus } from "lucide-react";

import { CompanyDialog } from "@/component/CompanyDialog";
import { Badge } from "@/component/ui/badge";
import { Button } from "@/component/ui/button";
import { Input, Select } from "@/component/ui/field";
import { Panel } from "@/component/ui/panel";
import { toast } from "@/component/ui/toast";
import { Toggle } from "@/component/ui/toggle";
import { PageHeader } from "@/layout/PageHeader";
import { listCareerSources, updateCareerSource } from "@/services";
import { PLATFORMS, describeResult, isCaptureOnly, isFailing } from "@/util/company";
import { ago, cn } from "@/util/helper";

const SHOW = {
    all: { label: "All companies", test: () => true },
    on: { label: "Switched on", test: (source) => source.enabled },
    off: { label: "Switched off", test: (source) => !source.enabled && !isCaptureOnly(source) },
    failing: { label: "Failing", test: isFailing },
    capture: { label: "Capture only", test: isCaptureOnly },
};

/** The company list discovery reads: what each one is on, and how its last run went. */
export default function Page() {
    const [sources, setSources] = useState(null);
    const [error, setError] = useState(null);
    const [text, setText] = useState("");
    const [show, setShow] = useState("all");
    const [platform, setPlatform] = useState("");
    // null, "new", or the company being edited.
    const [editing, setEditing] = useState(null);
    const loading = useRef(false);

    const load = useCallback(async () => {
        try {
            setSources(await listCareerSources());
            setError(null);
        } catch (failure) {
            setError(failure.message);
        }
    }, []);

    useEffect(() => {
        // A ref, not state: React's development double-mount fires the effect twice.
        if (loading.current) return;
        loading.current = true;
        load();
    }, [load]);

    // The switch moves first and snaps back if the server refuses.
    async function setEnabled(source, enabled) {
        const put = (value) =>
            setSources((rows) => rows.map((row) => (row.id === source.id ? { ...row, enabled: value } : row)));
        put(enabled);
        try {
            await updateCareerSource(source.id, { enabled });
        } catch (failure) {
            put(!enabled);
            toast.error(failure.message);
        }
    }

    function saved(name) {
        toast.success(`${name} saved.`);
        setEditing(null);
        load();
    }

    const wanted = text.trim().toLowerCase();
    const rows = (sources ?? []).filter(
        (source) =>
            source.name.toLowerCase().includes(wanted) &&
            SHOW[show].test(source) &&
            (!platform || (source.platform === platform && !isCaptureOnly(source)))
    );
    const count = (key) => (sources ?? []).filter(SHOW[key].test).length;

    return (
        <>
            <PageHeader
                title="Companies"
                subtitle={
                    sources
                        ? `${sources.length} companies · ${count("on")} switched on · ${count("capture")} Capture only`
                        : "The companies discovery reads."
                }
            >
                <Button onClick={() => setEditing("new")} disabled={!sources}>
                    <Plus />
                    Add company
                </Button>
            </PageHeader>

            {error ? (
                <Panel className="mb-5 flex items-start gap-2 px-5 py-4 text-13 text-risk-ink">
                    <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
                    <span className="grow">{error}</span>
                    <button type="button" className="shrink-0 underline" onClick={load}>
                        Try again
                    </button>
                </Panel>
            ) : null}

            <Panel className="overflow-hidden">
                <div className="flex flex-wrap items-center gap-3 border-b border-border px-5 py-4">
                    <Input
                        type="search"
                        aria-label="Search companies"
                        placeholder="Search companies"
                        value={text}
                        onChange={(event) => setText(event.target.value)}
                        className="w-[260px]"
                    />
                    <Select
                        aria-label="Show"
                        value={show}
                        onChange={(event) => setShow(event.target.value)}
                        className="w-[190px]"
                    >
                        {Object.entries(SHOW).map(([key, { label }]) => (
                            <option key={key} value={key}>
                                {label} ({count(key)})
                            </option>
                        ))}
                    </Select>
                    <Select
                        aria-label="Platform"
                        value={platform}
                        onChange={(event) => setPlatform(event.target.value)}
                        className="w-[170px]"
                    >
                        <option value="">Every platform</option>
                        {Object.entries(PLATFORMS).map(([key, { label }]) => (
                            <option key={key} value={key}>
                                {label}
                            </option>
                        ))}
                    </Select>
                </div>

                {!sources && !error ? (
                    <p className="px-5 py-4 text-13 text-muted-foreground">Loading your companies…</p>
                ) : null}
                {sources && !rows.length ? (
                    <p className="px-5 py-4 text-13 text-muted-foreground">
                        {sources.length ? "No company matches." : "No companies yet. Add one to start."}
                    </p>
                ) : null}

                {rows.map((source, i) => (
                    <Row
                        key={source.id}
                        source={source}
                        last={i === rows.length - 1}
                        onEdit={() => setEditing(source)}
                        onToggle={(enabled) => setEnabled(source, enabled)}
                    />
                ))}
            </Panel>

            {editing ? (
                <CompanyDialog
                    source={editing === "new" ? null : editing}
                    sources={sources}
                    onClose={() => setEditing(null)}
                    onSaved={saved}
                />
            ) : null}
        </>
    );
}

function Row({ source, last, onEdit, onToggle }) {
    const capture = isCaptureOnly(source);
    return (
        <div className={cn("flex items-center gap-5 px-5 py-3.5", !last && "border-b border-border")}>
            <div className="w-[260px] shrink-0">
                <div className="flex items-center gap-2">
                    <p className={cn("truncate text-[14px] font-medium", !source.enabled && "text-muted-foreground")}>
                        {source.name}
                    </p>
                    {isFailing(source) ? (
                        <Badge variant="attention">failed {source.failedRuns} runs</Badge>
                    ) : null}
                </div>
                {source.careersUrl ? (
                    <a
                        href={source.careersUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-0.5 inline-flex items-center gap-1 text-[12px] text-muted-foreground hover:text-foreground"
                    >
                        Careers page
                        <ExternalLink className="size-[11px]" />
                    </a>
                ) : null}
            </div>
            <div className="w-[120px] shrink-0">
                <Badge variant={capture ? "muted" : "outline"}>
                    {capture ? "Capture only" : (PLATFORMS[source.platform]?.label ?? source.platform)}
                </Badge>
            </div>
            <div className="min-w-0 grow">
                <p className="truncate text-13" title={source.lastResult?.error ?? undefined}>
                    {capture ? "Save its jobs with the extension" : describeResult(source.lastResult)}
                </p>
                <p className="mt-0.5 truncate text-[12px] text-muted-foreground" title={source.notes ?? undefined}>
                    {[source.lastRunAt ? `last run ${ago(source.lastRunAt)}` : null, source.notes]
                        .filter(Boolean)
                        .join(" · ")}
                </p>
            </div>
            <Button size="sm" variant="outline" onClick={onEdit} aria-label={`Edit ${source.name}`}>
                Edit
            </Button>
            <Toggle
                on={source.enabled}
                disabled={capture}
                label={`${source.enabled ? "Switch off" : "Switch on"} ${source.name}`}
                onChange={onToggle}
            />
        </div>
    );
}
