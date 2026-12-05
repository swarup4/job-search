import { greenhouse } from "@/features/ats/greenhouse";
import { lever } from "@/features/ats/lever";
import { linkedin } from "@/features/ats/linkedin";
import { firstFileInput, onDomain, type AtsAdapter } from "@/features/ats/types";
import { workday } from "@/features/ats/workday";
import type { AtsPlatform } from "@/shared/types";

export type { AtsAdapter } from "@/features/ats/types";

/** Any career page that is none of the four. The generic engine carries it. */
const generic: AtsAdapter = {
    platform: "other",
    domains: [],
    matches: () => true,
    root: (doc) => doc.querySelector("form") ?? doc.body,
    resumeInput: (doc) => firstFileInput(doc),
};

const ADAPTERS = [lever, greenhouse, workday, linkedin];

/** The board a URL is on, from the host alone — no page needed, so the worker can ask. */
export function platformForHost(hostname: string): AtsPlatform {
    return ADAPTERS.find((adapter) => onDomain(hostname, adapter.domains))?.platform ?? "other";
}

export function detect(doc: Document = document): AtsAdapter {
    const url = new URL(doc.location.href);
    return ADAPTERS.find((adapter) => adapter.matches(url, doc)) ?? generic;
}
