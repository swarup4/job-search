import type { AtsPlatform } from "@/shared/types";

/**
 * What one job board needs beyond the generic engine. Every hook is optional:
 * an adapter exists to correct the generic behaviour, not to replace it, so a
 * selector drifting out of date degrades to "generic engine only" rather than
 * to nothing working.
 */
export interface AtsAdapter {
    readonly platform: AtsPlatform;
    /** The board's own domains. The worker reads the tab's platform from these alone. */
    readonly domains: readonly string[];
    matches(url: URL, doc: Document): boolean;
    /** The application form, when the page holds other forms (search, login). */
    root?(doc: Document): ParentNode | null;
    /** Why the form cannot be filled yet, e.g. an unopened Easy Apply modal. */
    blocked?(doc: Document): string | null;
    resumeInput?(doc: Document): HTMLInputElement | null;
}

/** The domain itself or a subdomain of it — never "notlinkedin.com" for "linkedin.com". */
export function onDomain(hostname: string, domains: readonly string[]): boolean {
    return domains.some((domain) => hostname === domain || hostname.endsWith(`.${domain}`));
}

export function firstFileInput(root: ParentNode, pattern = /resume|cv|curriculum/i): HTMLInputElement | null {
    const inputs = Array.from(root.querySelectorAll<HTMLInputElement>("input[type='file']"));
    const named = inputs.find(
        (input) =>
            pattern.test(input.name) ||
            pattern.test(input.id) ||
            pattern.test(input.getAttribute("aria-label") ?? "") ||
            pattern.test(input.closest("[class], [data-testid]")?.className.toString() ?? ""),
    );
    return named ?? inputs[0] ?? null;
}
