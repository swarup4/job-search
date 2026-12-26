"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, FileText, Loader2, RefreshCw, RotateCw } from "lucide-react";

import {
    ApiError,
    getBaseResume,
    getBaseResumePdf,
    listTemplates,
    renderTemplate,
    saveBaseResume,
} from "@/services";
import { Button } from "@/component/ui/button";
import { Panel, PanelBody } from "@/component/ui/panel";
import { ResumeView } from "@/component/ResumeView";
import { toast } from "@/component/ui/toast";

/**
 * The one default resume: My Details rendered into the one template.
 *
 * The stored `.tex` is a snapshot that does not follow later edits to My Details, so
 * Regenerate renders it again and stores the result.
 */
export function ResumeReview() {
    // undefined while loading; null when none has been created yet.
    const [resume, setResume] = useState(undefined);
    const [loadError, setLoadError] = useState(null);
    const [attempt, setAttempt] = useState(0);
    const [busy, setBusy] = useState(false);

    useEffect(() => {
        let live = true;
        setLoadError(null);
        getBaseResume()
            .then((found) => live && setResume(found))
            .catch((failure) => {
                if (!live) return;
                setLoadError(
                    failure instanceof ApiError ? failure.message : "Could not load your resume."
                );
            });
        return () => {
            live = false;
        };
    }, [attempt]);

    async function generate() {
        setBusy(true);
        try {
            const [template] = await listTemplates();
            if (!template) {
                toast.error("The resume template is not stored yet. Run import_templates.py in server.");
                return;
            }
            const { tex } = await renderTemplate(template.id);
            setResume(await saveBaseResume({ templateId: template.id, tex }));
            toast.success("Resume saved from your latest details.");
        } catch (failure) {
            toast.error(
                failure instanceof ApiError ? failure.message : "Could not generate the resume."
            );
        } finally {
            setBusy(false);
        }
    }

    async function downloadPdf() {
        try {
            save(await getBaseResumePdf(), filenameFor(resume.templateName, "pdf"));
        } catch (failure) {
            toast.error(
                failure instanceof ApiError ? failure.message : "Could not compile the PDF."
            );
        }
    }

    if (loadError) {
        return (
            <Panel>
                <PanelBody className="flex flex-col items-start gap-3 py-8">
                    <p className="flex items-start gap-2 text-13 text-risk-ink">
                        <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
                        {loadError}
                    </p>
                    <Button size="sm" variant="outline" onClick={() => setAttempt((n) => n + 1)}>
                        <RotateCw />
                        Try again
                    </Button>
                </PanelBody>
            </Panel>
        );
    }

    if (resume === undefined) {
        return (
            <Panel>
                <PanelBody className="flex items-center gap-2.5 py-8 text-13 text-muted-foreground">
                    <Loader2 className="size-[14px] animate-spin" />
                    Loading your resume…
                </PanelBody>
            </Panel>
        );
    }

    if (resume === null) {
        return (
            <Panel>
                <PanelBody className="flex flex-col items-start gap-3 py-8">
                    <p className="text-13 text-muted-foreground">
                        You have no resume yet. It is made from My details, so fill those in first.
                    </p>
                    <Button size="sm" onClick={generate} disabled={busy}>
                        {busy ? <Loader2 className="animate-spin" /> : <FileText />}
                        Create resume
                    </Button>
                </PanelBody>
            </Panel>
        );
    }

    return (
        <div className="flex flex-col gap-5">
            <Panel className="p-4">
                <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
                    <div className="min-w-0">
                        <p className="text-[14px] font-medium">Your default resume</p>
                        <p className="mt-0.5 text-[12.5px] text-muted-foreground">
                            Saved {when(resume.updatedAt)}
                        </p>
                    </div>
                    <span className="grow" />
                    <Button size="sm" onClick={generate} disabled={busy}>
                        {busy ? <Loader2 className="animate-spin" /> : <RefreshCw />}
                        Regenerate resume
                    </Button>
                </div>
            </Panel>

            <ResumeView
                tex={resume.tex}
                filename={filenameFor(resume.templateName)}
                onDownloadPdf={downloadPdf}
                busy={busy}
                busyLabel="Regenerating from your details…"
            />
        </div>
    );
}

/** Mirrors `service.tex_filename` — a download name, not an identifier. */
function filenameFor(name, extension = "tex") {
    const safe = name.replace(/[^A-Za-z0-9]+/g, "_").replace(/^_|_$/g, "") || "resume";
    return `${safe}.${extension}`;
}

/**
 * The PDF arrives as bytes, not as a URL: the request carries a bearer token, so it
 * cannot be an `<a href>` the browser fetches by itself. Hence the one synthesised
 * click in this codebase — there is no anchor the user could have clicked instead.
 */
function save(blob, filename) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
}

function when(timestamp) {
    return new Date(timestamp).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
    });
}
