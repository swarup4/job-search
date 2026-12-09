"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Clock, Loader2, MapPin, RotateCw, ScanText, Search } from "lucide-react";
import { PageHeader } from "@/layout/PageHeader";
import { EnrichJobs, EnrichmentProgress, hadProblem, useEnrichment } from "@/component/Enrichment";
import { toListItem } from "@/component/JobList";
import { Panel, PanelBody } from "@/component/ui/panel";
import { Badge } from "@/component/ui/badge";
import { Button, buttonVariants } from "@/component/ui/button";
import { Tooltip } from "@/component/ui/tooltip";
import { toast } from "@/component/ui/toast";
import { ApiError, getJob, listUnenriched } from "@/services";
import { ROUTES } from "@/routes";
import { ThinBar } from "@/component/Progress";
import { useNow } from "@/hooks/useRun";
import { FAST_MS, msOf } from "@/hooks/useSteps";
import { clock } from "@/lib/progress";

const PAGE = 50;

const STEP = { techStack: "Reading the tech stack…", details: "Copying the details…" };

// A row's state from its Process record when this page saw nothing happen to it.
const RECORD_PHASE = { running: "processing", failed: "failed" };

/**
 * Every job the model has not read yet, newest first. Process one row, several (each
 * click queues behind the one in hand), or all of them from the header. A processed row
 * stays on the page with what was read, until the next visit.
 */
export default function Page() {
  const [data, setData] = useState({ status: "loading", jobs: [], total: 0 });
  // jobId → { phase: queued | processing | done | failed | skipped, step, error, job }
  const [rows, setRows] = useState({});
  const [loadingMore, setLoadingMore] = useState(false);
  const fetching = useRef(false);

  const mark = useCallback((jobId, change) => {
    setRows((current) => ({ ...current, [jobId]: { ...current[jobId], ...change } }));
  }, []);

  /** The fields the model filled, so the row can show them. */
  const refresh = useCallback(
    async (jobId) => {
      try {
        const job = await getJob(jobId);
        if (job) mark(jobId, { job });
      } catch {
        // The row already says it was processed; the fields are a bonus.
      }
    },
    [mark]
  );

  const enrichment = useEnrichment({
    onEvent: (event, { replay }) => {
      switch (event.type) {
        case "queued":
          for (const id of event.jobIds) mark(id, { phase: "queued" });
          break;
        case "job_started":
          mark(event.jobId, { phase: "processing", step: null, error: null });
          break;
        case "step_started":
          mark(event.jobId, { step: event.step });
          break;
        case "job_done":
          if (event.skipped) mark(event.jobId, { phase: "skipped" });
          else if (hadProblem(event)) mark(event.jobId, { phase: "failed", error: problemOf(event) });
          else mark(event.jobId, { phase: "done" });
          // A joined run replays every job it has done; one fetch each would be a burst.
          if (!event.error && !replay) refresh(event.jobId);
          break;
        default:
          break;
      }
    },
  });

  const load = useCallback(async () => {
    try {
      const page = await listUnenriched({ limit: PAGE });
      setData({ status: "ready", jobs: page.jobs, total: page.total });
    } catch (failure) {
      setData({ status: "error", jobs: [], total: 0, error: messageOf(failure) });
    }
  }, []);

  useEffect(() => {
    // A ref, not state: React's development double-mount fires the effect twice.
    if (fetching.current) return;
    fetching.current = true;
    load();
  }, [load]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      // Processed rows have left the server's list but stay on this page, so skip by
      // what is still unread here, and drop any repeat.
      const page = await listUnenriched({ limit: PAGE, skip: loadedUnread });
      setData((current) => {
        const seen = new Set(current.jobs.map((job) => job.id));
        return { ...current, jobs: [...current.jobs, ...page.jobs.filter((job) => !seen.has(job.id))], total: page.total };
      });
    } catch (failure) {
      toast.error(messageOf(failure));
    } finally {
      setLoadingMore(false);
    }
  }

  async function processOne(jobId) {
    mark(jobId, { phase: "queued", error: null });
    const outcome = await enrichment.process([jobId]);
    if (outcome?.error) mark(jobId, { phase: "failed", error: outcome.error });
  }

  const { jobs } = data;
  // Running from another tab, or a run this page is not following: read those rows again
  // until their Process step ends.
  const watched = jobs
    .filter((job) => !rows[job.id]?.phase && job.steps?.process?.state === "running")
    .map((job) => job.id)
    .join(",");
  useEffect(() => {
    if (!watched) return undefined;
    const timer = setInterval(async () => {
      for (const id of watched.split(",")) {
        const fresh = await getJob(id).catch(() => null);
        if (!fresh) continue;
        if (fresh.processed) mark(id, { phase: "done", job: fresh });
        setData((current) => ({ ...current, jobs: current.jobs.map((job) => (job.id === id ? fresh : job)) }));
      }
    }, FAST_MS);
    return () => clearInterval(timer);
  }, [watched, mark]);

  const names = useMemo(() => Object.fromEntries(jobs.map((job) => [job.id, job])), [jobs]);
  const unread = enrichment.unread ?? data.total;
  const loadedUnread = jobs.filter((job) => !["done", "skipped"].includes(rows[job.id]?.phase)).length;

  return (
    <>
      <PageHeader
        title="Unprocessed jobs"
        subtitle="Jobs the model hasn't read yet. Processing one fills its tech stack, experience, salary, work mode and job type, so Search can filter on it. One local model call each, no match score."
      >
        <EnrichJobs enrichment={enrichment} />
      </PageHeader>

      <EnrichmentProgress enrichment={enrichment} names={names} className="mb-4" />

      {data.status === "loading" ? <p className="text-[13px] text-muted-foreground">Loading unprocessed jobs…</p> : null}

      {data.status === "error" ? (
        <Panel className="flex items-start gap-2 px-5 py-4 text-[13px] text-risk-ink">
          <AlertTriangle className="mt-0.5 size-[14px] shrink-0" />
          {data.error}
        </Panel>
      ) : null}

      {data.status === "ready" && jobs.length === 0 ? (
        <Panel>
          <PanelBody className="py-16 text-center">
            <span className="mx-auto grid size-12 place-items-center rounded-full bg-secondary text-muted-foreground">
              <CheckCircle2 className="size-5" />
            </span>
            <p className="mt-4 text-[15px] font-medium">Every job has been processed</p>
            <p className="mx-auto mt-2 max-w-[46ch] text-[13.5px] text-muted-foreground">
              New jobs from the next discovery run show up here.
            </p>
            <Link href={ROUTES.search} className={buttonVariants({ className: "mt-5" })}>
              <Search />
              Search jobs
            </Link>
          </PanelBody>
        </Panel>
      ) : null}

      {jobs.length > 0 ? (
        <>
          <p className="mb-4 text-[14px]">
            <span className="font-semibold">{unread}</span>
            <span className="text-muted-foreground"> job{unread === 1 ? "" : "s"} not processed yet</span>
          </p>
          <div className="flex flex-col gap-3">
            {jobs.map((job) => (
              <Row
                key={job.id}
                job={job}
                row={rows[job.id]}
                timing={enrichment.timeline[job.id]}
                onProcess={() => processOne(job.id)}
              />
            ))}
          </div>
          {loadedUnread < unread ? (
            <div className="mt-5 flex justify-center">
              <Button variant="outline" onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? <Loader2 className="animate-spin" /> : null}
                {loadingMore ? "Loading…" : `Load more (${unread - loadedUnread} more)`}
              </Button>
            </div>
          ) : null}
        </>
      ) : null}
    </>
  );
}

function Row({ job, row, timing, onProcess }) {
  const item = toListItem(row?.job ?? job, null);
  // What this page saw happen wins; otherwise the job's Process record, so a reload keeps it.
  const record = job.steps?.process;
  const phase = row?.phase ?? RECORD_PHASE[record?.state] ?? "idle";
  const error = row?.phase ? row.error : record?.state === "failed" ? record.error : null;
  const started = timing ?? (record?.state === "running" ? { startedAt: msOf(record.startedAt) } : null);
  const read = row?.job;

  return (
    <Panel className="px-5 py-4">
      <div className="flex items-center gap-5">
        <div className="min-w-0 grow">
          <Link
            href={ROUTES.job(job.id, "unprocessed")}
            className="line-clamp-1 text-[15.5px] font-medium hover:text-primary"
          >
            {item.role}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted-foreground">
            <span>{item.company}</span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="size-[13px]" />
              {item.location}
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock className="size-[13px]" />
              {item.posted}
            </span>
            <Badge variant="source">{item.source}</Badge>
          </div>
          {read && phase === "done" ? <ReadFields job={read} item={item} /> : null}
          {phase === "failed" && error ? (
            <p className="mt-2 flex items-start gap-1.5 text-[12.5px] text-risk-ink">
              <AlertTriangle className="mt-0.5 size-[13px] shrink-0" />
              {error}
            </p>
          ) : null}
        </div>

        <div className="flex w-[220px] shrink-0 justify-end">
          <RowAction phase={phase} step={row?.step} timing={started} onProcess={onProcess} />
        </div>
      </div>
    </Panel>
  );
}

function RowAction({ phase, step, timing, onProcess }) {
  switch (phase) {
    case "queued":
      return (
        <span className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground">
          <Clock className="size-[14px]" />
          Queued
        </span>
      );
    case "processing":
      return (
        <Tooltip content={STEP[step] ?? "Processing…"}>
          <span className="flex w-full flex-col gap-1.5 text-[13px] text-primary">
            <span className="flex items-center gap-2">
              <span className="grow truncate">{STEP[step] ?? "Processing…"}</span>
              <Elapsed from={timing?.startedAt} />
            </span>
            <ThinBar pct={55} />
          </span>
        </Tooltip>
      );
    case "done":
      return (
        <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-primary">
          <CheckCircle2 className="size-[14px]" />
          Processed
          {timing?.startedAt && timing?.finishedAt ? (
            <span className="ml-2 font-mono font-normal text-muted-foreground">{clock(timing.finishedAt - timing.startedAt)}</span>
          ) : null}
        </span>
      );
    case "skipped":
      return <span className="text-[13px] text-muted-foreground">Already processed</span>;
    case "failed":
      return (
        <Button size="sm" variant="outline" onClick={onProcess}>
          <RotateCw />
          Retry
        </Button>
      );
    default:
      return (
        <Button size="sm" variant="soft" onClick={onProcess}>
          <ScanText />
          Process
        </Button>
      );
  }
}

/** Time since `from`, counting while the row is processing. */
function Elapsed({ from }) {
  const now = useNow(Boolean(from));
  return <span className="w-10 text-right font-mono text-muted-foreground">{from ? clock(now - from) : ""}</span>;
}

/** What the model read: the stack as chips, then the details it found. */
function ReadFields({ job, item }) {
  const stack = job.techStack ?? [];
  const details = [item.mode, item.type, job.experienceBand, job.salaryText].filter(Boolean);
  return (
    <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
      {stack.length ? (
        stack.map((tech) => (
          <Badge key={tech} variant="soft">
            {tech}
          </Badge>
        ))
      ) : (
        <span className="text-[12.5px] text-muted-foreground">Names no technology</span>
      )}
      {details.map((detail) => (
        <Badge key={detail} variant="muted">
          {detail}
        </Badge>
      ))}
    </div>
  );
}

function problemOf(outcome) {
  if (outcome.error) return outcome.error;
  const failed = Object.entries(outcome.steps ?? {}).find(([, step]) => !step.ok);
  return failed ? `${failed[0]}: ${failed[1].note}` : "Could not be read.";
}

function messageOf(failure) {
  return failure instanceof ApiError ? failure.message : "Could not load unprocessed jobs.";
}
