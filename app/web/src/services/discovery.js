import { aiInstance, axiosInstance } from "@/lib/axiosInstance";

/**
 * Career-page scraping. The company list lives on the API server; a run is started
 * on the AI tier (`startRun("discovery")`), which scrapes as the signed-in user with
 * the token forwarded on the request.
 */

/** GET /api/career-source — every registered company with its last run's result. */
export function listCareerSources() {
    return axiosInstance.get("/career-source");
}

/** POST /api/career-source — answers with the new id only. */
export function createCareerSource(source) {
    return axiosInstance.post("/career-source", source);
}

// A slow careers site, with the AI tier's own retries, outlasts the default 15 seconds.
const CAREER_SITE_TIMEOUT_MS = 90_000;

/** POST /api/companies/detect on the AI tier — the platform behind a careers address.
 * Saves nothing. */
export function detectCompany(url) {
    return aiInstance.post("/companies/detect", { url }, { timeout: CAREER_SITE_TIMEOUT_MS });
}

/** POST /api/companies/test on the AI tier — reads the board once with the saved Search
 * targets. Stores no job. */
export function testBoard(platform, config) {
    return aiInstance.post("/companies/test", { platform, config }, { timeout: CAREER_SITE_TIMEOUT_MS });
}

/** PATCH /api/career-source/{id} — any of `enabled`, `careersUrl`, `mode`, `platform`, `config`. */
export function updateCareerSource(sourceId, changes) {
    return axiosInstance.patch(`/career-source/${sourceId}`, changes);
}

/** GET /api/settings on the AI tier — the scrape filter and models actually in use. */
export function getTierSettings() {
    return aiInstance.get("/settings");
}
