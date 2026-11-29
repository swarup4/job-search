import { aiInstance } from "@/lib/axiosInstance";

// One model call and a few reads — usually seconds, but a slow hosted model can
// outlast the 15s default, and a timeout here would hide a resume that was stored.
const TAILOR_TIMEOUT_MS = 90000;

/** POST /api/tailoring/{jobId} — tailor the default resume to this job's selected
 * keywords and store it as a new version. 409 before a selection or a default resume. */
export function tailorResume(jobId) {
    return aiInstance.post(`/tailoring/${jobId}`, null, { timeout: TAILOR_TIMEOUT_MS });
}

// One embedding call over the resume's bullets; the local model can take a few seconds.
const CUTS_TIMEOUT_MS = 60000;

/** POST /api/tailoring/{jobId}/cuts — bullets least related to the job, least first.
 * Bullets carrying a keyword you ticked are never offered. */
export function suggestCuts(jobId) {
    return aiInstance.post(`/tailoring/${jobId}/cuts`, null, { timeout: CUTS_TIMEOUT_MS });
}

/** POST /api/tailoring/{jobId}/cut — a new resume version without the ticked bullets. */
export function applyCuts(jobId, lines) {
    return aiInstance.post(`/tailoring/${jobId}/cut`, { lines });
}
