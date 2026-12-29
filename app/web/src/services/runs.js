import { AI_URL, aiInstance } from "@/lib/axiosInstance";
import { followEvents } from "@/lib/eventStream";

/**
 * Background runs on the AI tier, all shaped the same way under `/api/runs/{kind}`:
 *
 * - `discovery` — scrape the enabled career sources for new jobs. `{ agent: true }` lets
 *   the search agent try other titles until the limit is met; `{ openSearch: true }` also
 *   searches companies outside the list
 * - `followup` — draft a message for each application past its follow-up date
 * - `analysis` — details, tech stack and match for chosen or newest jobs. `{ jobIds }`
 *   is queued into your run if one is going
 * - `scoring` — a match score for every job you have none for yet
 * - `enrichment` — read unread postings into their tech stack and details, no match.
 *   `{ jobIds }` for chosen ones (queued into your run if one is going), no body for all
 *
 * `POST /start` starts one (or answers yours, while it is going); `GET /events` streams
 * your latest from `run_started`, which carries the run — or answers 204 when there is
 * none, which `followRun` resolves as `{ none: true }`.
 */

/** POST /api/runs/{kind}/start. Analysis takes `{ jobIds }` or `{ newest }`; the others no body. */
export function startRun(kind, body) {
    return aiInstance.post(`/runs/${kind}/start`, body);
}

/** POST /api/runs/{kind}/stop — end your run after the job in hand. Enrichment only. */
export function stopRun(kind) {
    return aiInstance.post(`/runs/${kind}/stop`);
}

/**
 * GET /api/runs/{kind}/events — the run's progress as server-sent events, closing after
 * `run_done`. `{ none: true }` when you have no run of this kind yet.
 */
export function followRun(kind, { onEvent, lastEventId = null, signal }) {
    return followEvents(`/runs/${kind}/events`, { baseURL: AI_URL, tier: "AI tier", onEvent, lastEventId, signal });
}
