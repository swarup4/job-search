import { axiosInstance, orNull } from "@/lib/axiosInstance";

/**
 * POST /api/job/search — the Search screen. Empty fields are dropped; `total` counts every
 * match and `jobs` is one page of them, newest first.
 */
export function searchJobs(filters, { limit = 20, skip = 0 } = {}) {
    const body = Object.fromEntries(
        Object.entries(filters).filter(([, value]) => value !== "" && value != null)
    );
    return axiosInstance.post("/job/search", { ...body, limit, skip });
}

/**
 * GET /api/job/getJobDetails/{id} — the job and its description in one read (a
 * `$lookup` on the server). `description` is null when none is stored; the whole
 * answer is null when the job is gone.
 */
export function getJobDetails(jobId) {
    return orNull(axiosInstance.get(`/job/getJobDetails/${jobId}`));
}

/** GET /api/job/getJob/{id} — null when the job is gone, which a stale link makes normal. */
export function getJob(jobId) {
    return orNull(axiosInstance.get(`/job/getJob/${jobId}`));
}

/** PATCH /api/job/updateJob/{id} — listing details only; where you stand is an application. */
export function updateJob(jobId, changes) {
    return axiosInstance.patch(`/job/updateJob/${jobId}`, changes);
}

/** GET /api/job/countries — `{ country, code, cities }` for every country the server
 * recognises; `cities` are those in the stored jobs first, then known ones. */
export function listCountries() {
    return axiosInstance.get("/job/countries");
}

/**
 * GET /api/job/unenriched — live jobs whose posting the model has not read yet, newest
 * first: `{ total, jobs }`, one page of them.
 */
export function listUnenriched({ limit = 50, skip = 0 } = {}) {
    return axiosInstance.get("/job/unenriched", { params: { limit, skip } });
}

/** GET /api/job/unenriched?limit=0 — how many live jobs have not been read into their fields yet. */
export async function countUnenriched() {
    return (await axiosInstance.get("/job/unenriched", { params: { limit: 0 } })).total;
}

/** GET /api/job/technologies — every technology in a live job's stack, most common first. */
export function listTechnologies() {
    return axiosInstance.get("/job/technologies");
}
