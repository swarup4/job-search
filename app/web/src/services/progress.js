import { API_URL, axiosInstance, orNull } from "@/lib/axiosInstance";
import { followEvents } from "@/lib/eventStream";

/**
 * GET /api/progress/active — your running steps and those that finished in the last
 * 10 s, oldest start first: `[{ jobId, step, title, company, state, startedAt,
 * finishedAt, error, note, attempts, runId }]`. `step` is process, match, tailor or
 * interviewPrep.
 */
export function getActiveSteps() {
    return axiosInstance.get("/progress/active");
}

/**
 * GET /api/progress/streamActive — the same list, pushed on connect and again whenever
 * any step starts or ends. Never ends by itself; abort `signal` to close it.
 */
export function followActiveSteps({ onSteps, signal }) {
    return followEvents("/progress/streamActive", { baseURL: API_URL, tier: "API", onEvent: onSteps, signal });
}

/**
 * GET /api/job/steps/{id} — the job's Process step and your Match, Resume tailor and
 * Interview prep, each `{ state, startedAt, finishedAt, error, note, attempts }`. A
 * step that never ran is `waiting`; one stuck for 20 minutes reads `failed`. Null when
 * the job is gone.
 */
export function getJobSteps(jobId) {
    return orNull(axiosInstance.get(`/job/steps/${jobId}`));
}
