"use client";

import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";

import { getJobDetails } from "@/services";
import { InterviewPrep } from "@/component/InterviewPrep";
import { PageHeader } from "@/layout/PageHeader";
import { ROUTES } from "@/routes";

/** Interview prep for one job: a tab per round, with questions and answers. */
export default function Page() {
    const { id: jobId } = useParams();
    const from = useSearchParams().get("from") ?? undefined;
    const [job, setJob] = useState(null);

    useEffect(() => {
        // Only the subtitle needs the job; the prep loads and reports its own errors.
        getJobDetails(jobId)
            .then(setJob)
            .catch(() => {});
    }, [jobId]);

    return (
        <>
            <Link
                href={ROUTES.job(jobId, from)}
                className="mb-4 inline-flex items-center gap-1.5 text-[13.5px] text-muted-foreground hover:text-primary"
            >
                <ChevronLeft className="size-4" />
                Back to job
            </Link>
            <PageHeader title="Interview prep" subtitle={job ? `${job.title} · ${job.company}` : undefined} />
            <InterviewPrep jobId={jobId} />
        </>
    );
}
