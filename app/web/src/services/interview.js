import { aiInstance, axiosInstance } from "@/lib/axiosInstance";

// One model call with a longer reply than tailoring's; a local model can take a while.
const PREP_TIMEOUT_MS = 120000;

/** GET /api/application/prep/{jobId} — the stored pack; 404 before one is built. */
export function getInterviewPrep(jobId) {
    return axiosInstance.get(`/application/prep/${jobId}`);
}

/** POST /api/interview/{jobId} on the AI tier — build the pack and store it. 409 for an
 * unscored or set-aside job. */
export function buildInterviewPrep(jobId) {
    return aiInstance.post(`/interview/${jobId}`, null, { timeout: PREP_TIMEOUT_MS });
}
