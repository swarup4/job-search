"use client";

import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";

import { ApiError, getResumeLayout } from "@/services";
import { Panel } from "@/component/ui/panel";

/**
 * The compiled tailored resume, checked: longer than its base resume, a heading left
 * at the foot of a page, or contact details and selected keywords lost from its text.
 * Shown only when something is wrong; never fixed silently.
 * `version` re-runs the check after a re-tailor.
 */
export function LayoutCheck({ jobId, version, children }) {
    const [report, setReport] = useState(null);
    const [error, setError] = useState(null);

    useEffect(() => {
        setReport(null);
        setError(null);
        getResumeLayout(jobId)
            .then(setReport)
            .catch((failure) =>
                setError(failure instanceof ApiError ? failure.message : "Could not check the layout.")
            );
    }, [jobId, version]);

    if (error) {
        return (
            <Panel className="mb-5 flex items-start gap-2 p-4 text-[13px] text-muted-foreground">
                <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
                Layout not checked: {error}
            </Panel>
        );
    }
    if (!report || report.ok) return null;

    return (
        <Panel className="mb-5 flex flex-col gap-2 border-l-4 border-attention-solid p-4">
            <p className="flex items-center gap-2 text-[14px] font-medium text-attention-ink">
                <AlertTriangle className="size-[15px]" />
                Check the layout before you send this
            </p>
            {report.overTarget ? (
                <p className="text-[13.5px]">
                    It runs to {report.pages} pages; your base resume is {report.targetPages}.
                </p>
            ) : null}
            {report.strandedHeadings.length ? (
                <p className="text-[13.5px]">
                    A heading sits alone at the foot of a page: {report.strandedHeadings.join(", ")}.
                </p>
            ) : null}
            {report.missingContacts.length ? (
                <p className="text-[13.5px]">
                    Contact details missing from the PDF's text: {report.missingContacts.join(", ")}.
                </p>
            ) : null}
            {report.missingKeywords.length ? (
                <p className="text-[13.5px]">
                    Keywords you selected that the PDF's text does not contain:{" "}
                    {report.missingKeywords.join(", ")}.
                </p>
            ) : null}
            {children ? children(report) : null}
        </Panel>
    );
}
