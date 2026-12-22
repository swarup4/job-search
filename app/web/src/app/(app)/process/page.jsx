"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { PageHeader } from "@/layout/PageHeader";
import { JobList, toListItem } from "@/component/JobList";
import { Panel } from "@/component/ui/panel";
import { Button } from "@/component/ui/button";
import { ApiError, searchJobs, setShortlisted } from "@/services";
import { useRefreshStatus } from "@/hooks/useStatus";

const PAGE = 20;

/** Every job the model has read (moved off Unprocessed), newest first. */
export default function Page() {
    const [data, setData] = useState({ status: "loading", items: [], total: 0 });
    const [loadingMore, setLoadingMore] = useState(false);
    const fetching = useRef(false);
    const refreshStatus = useRefreshStatus();

    const load = useCallback(async (skip) => {
        try {
            const result = await searchJobs({ processed: true }, { limit: PAGE, skip });
            setData((current) => ({
                status: "ready",
                items: [...(skip ? current.items : []), ...rowsFor(result.jobs)],
                total: result.total,
            }));
        } catch (failure) {
            setData((current) => ({
                ...current,
                status: "error",
                error: failure instanceof ApiError ? failure.message : "Could not load the jobs.",
            }));
        }
    }, []);

    useEffect(() => {
        // A ref, not state: React's development double-mount fires the effect twice.
        if (fetching.current) return;
        fetching.current = true;
        load(0);
    }, [load]);

    async function loadMore() {
        setLoadingMore(true);
        try {
            await load(data.items.length);
        } finally {
            setLoadingMore(false);
        }
    }

    async function toggleShortlist(job, next) {
        await setShortlisted(job.id, next);
        refreshStatus();
    }

    const { items, total } = data;

    return (
        <>
            <PageHeader title="Process jobs" subtitle={data.status === "ready" ? `${total} job${total === 1 ? "" : "s"}` : null} />

            {data.status === "loading" ? <p className="text-[13px] text-muted-foreground">Loading jobs…</p> : null}

            {data.status === "error" ? (
                <Panel className="mb-4 flex items-start gap-2 px-5 py-4 text-[13px] text-risk-ink">
                    <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
                    {data.error}
                </Panel>
            ) : null}

            {data.status === "ready" && !items.length ? (
                <p className="text-[13px] text-muted-foreground">No processed jobs yet.</p>
            ) : null}

            <JobList jobs={items} from="process" onShortlist={toggleShortlist} />

            {items.length < total ? (
                <div className="mt-5 flex justify-center">
                    <Button variant="outline" onClick={loadMore} disabled={loadingMore}>
                        {loadingMore ? "Loading…" : `Load more (${total - items.length} left)`}
                    </Button>
                </div>
            ) : null}
        </>
    );
}

function rowsFor(jobs) {
    return jobs.map((hit) => toListItem(hit, hit.score == null ? null : hit, { shortlisted: hit.shortlisted }));
}
