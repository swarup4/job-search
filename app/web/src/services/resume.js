import { axiosInstance, orNull } from "@/lib/axiosInstance";

/** GET /api/resume/{jobId} — the latest tailored .tex. Null before tailoring runs. */
export function getResume(jobId) {
    return orNull(axiosInstance.get(`/resume/getResume/${jobId}`));
}

/** GET /api/resume/base — the default resume. Null until one is submitted. */
export function getBaseResume() {
    return orNull(axiosInstance.get("/resume/base"));
}

/** PUT /api/resume/base — store the approved .tex verbatim. Replaces any earlier one. */
export function saveBaseResume({ templateId, tex }) {
    return axiosInstance.put("/resume/base", { templateId: templateId, tex });
}

/** GET /api/resume/base/pdf — the stored .tex compiled by pdflatex. */
export function getBaseResumePdf() {
    return axiosInstance.get("/resume/base/pdf", { responseType: "blob" });
}

/** GET /api/resume/pdf/{jobId} — the latest tailored .tex compiled by pdflatex. */
// Two pdflatex runs, the tailored resume and its base; slower than a plain read.
const LAYOUT_TIMEOUT_MS = 60000;

/** GET /api/resume/layout/{jobId} — the tailored PDF's pages against the base resume's,
 * and any heading stranded at the foot of a page. */
export function getResumeLayout(jobId) {
    return axiosInstance.get(`/resume/layout/${jobId}`, { timeout: LAYOUT_TIMEOUT_MS });
}

export function getResumePdf(jobId) {
    return axiosInstance.get(`/resume/pdf/${jobId}`, { responseType: "blob" });
}
