/** What the Companies page and the Settings rail both say about a career source. */

// `keys` mirrors CONFIG_KEYS on the server, which refuses anything else.
export const PLATFORMS = {
    workday: { label: "Workday", keys: ["tenant", "wd", "site"] },
    oracle: { label: "Oracle", keys: ["host", "site"] },
    greenhouse: { label: "Greenhouse", keys: ["board"] },
    lever: { label: "Lever", keys: ["board"] },
    successfactors: { label: "SuccessFactors", keys: ["host"] },
    avature: { label: "Avature", keys: ["host", "site"] },
    beesite: { label: "BeeSite", keys: ["host"] },
    atlassian: { label: "Atlassian", keys: [] },
    zwayam: { label: "Zwayam", keys: ["host", "company"] },
    sitemap: { label: "Sitemap", keys: ["host"] },
};

// One bad run is often a passing outage; two in a row is worth a look.
const FAILING_AFTER = 2;

export function isCaptureOnly(source) {
    return source.mode === "capture_only";
}

/** A company switched off is not scraped, so its old failures are no longer news. */
export function isFailing(source) {
    return source.enabled && source.failedRuns >= FAILING_AFTER;
}

export function describeResult(result) {
    if (!result) return "not run yet";
    if (result.skipped) return "skipped — limit reached";
    if (result.blocked) return "blocked by robots.txt";
    if (result.error && !result.new && !result.duplicate) return `error — ${result.error}`;

    const parts = [`${result.new} new`, `${result.duplicate} already stored`];
    if (result.failed) parts.push(`${result.failed} failed`);
    return parts.join(" · ");
}

/** Another company already reading the same board: its jobs would arrive under two names. */
export function sameBoard(sources, { platform, config }, exceptId) {
    const board = (row) => JSON.stringify(PLATFORMS[row.platform]?.keys.map((key) => row.config[key]?.toLowerCase()));
    return sources.find(
        (source) =>
            source.id !== exceptId &&
            source.platform === platform &&
            !isCaptureOnly(source) &&
            board(source) === board({ platform, config })
    );
}
