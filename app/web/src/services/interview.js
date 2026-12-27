import { aiInstance, axiosInstance } from "@/lib/axiosInstance";

// Company research, then a call for every few question topics; a local model takes minutes.
const PREP_TIMEOUT_MS = 900000;

/** GET /api/application/prep/{jobId} — the stored pack; 404 before one is built. */
export function getInterviewPrep(jobId) {
    return axiosInstance.get(`/application/prep/${jobId}`);
}

/** POST /api/interview/{jobId}?round= on the AI tier — build one round and store it beside
 * the others; answers with them all. 409 for an unscored or set-aside job. */
export function buildInterviewPrep(jobId, round) {
    return aiInstance.post(`/interview/${jobId}`, null, { params: { round }, timeout: PREP_TIMEOUT_MS });
}

/** DELETE /api/application/prep/{jobId} — done with it: the pack is deleted. */
export function completeInterviewPrep(jobId) {
    return axiosInstance.delete(`/application/prep/${jobId}`);
}
