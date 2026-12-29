"use client";

import { useEffect, useState } from "react";

import { Button } from "@/component/ui/button";
import { ApiError, getCompanyByName, updateCareerSource } from "@/services";

/**
 * For a company open search found: keep it on your list, or never search it again. Hiding
 * leaves the jobs already stored, and can be undone here.
 */
export function OpenSearchCompany({ name }) {
    const [company, setCompany] = useState(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);

    useEffect(() => {
        let current = true;
        getCompanyByName(name).then(
            (found) => current && setCompany(found),
            (failure) => current && setError(messageOf(failure))
        );
        return () => {
            current = false;
        };
    }, [name]);

    async function change(changes) {
        setBusy(true);
        setError(null);
        try {
            setCompany(await updateCareerSource(company.id, changes));
        } catch (failure) {
            setError(messageOf(failure));
        } finally {
            setBusy(false);
        }
    }

    if (error && !company) return <p className="text-[12.5px] text-risk-ink">{error}</p>;
    if (!company) return null;

    return (
        <div className="flex flex-col gap-2.5">
            <p className="text-[12.5px] leading-relaxed text-muted-foreground">{describe(company)}</p>
            {company.directory ? (
                <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="soft" disabled={busy} onClick={() => change({ directory: false, enabled: true })}>
                        Add company
                    </Button>
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => change({ enabled: !company.enabled })}>
                        {company.enabled ? "Hide company" : "Undo hide"}
                    </Button>
                </div>
            ) : null}
            {error ? <p className="text-[12.5px] text-risk-ink">{error}</p> : null}
        </div>
    );
}

function describe({ directory, enabled }) {
    if (!directory) return "On your company list.";
    if (!enabled) return "Hidden. Open search finds no more of its jobs.";
    return "Found by open search. It is not on your company list.";
}

function messageOf(failure) {
    return failure instanceof ApiError ? failure.message : "Could not reach the company list.";
}
