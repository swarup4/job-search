/**
 * Small pure helpers shared across the app. Nothing here may import React or touch
 * the DOM — that is what keeps it safe to call from anywhere: server components,
 * client components and plain services alike.
 */

import { clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// `text-13` is a theme font size (globals.scss); unregistered, twMerge reads it as a colour and drops it.
const twMerge = extendTailwindMerge({ extend: { theme: { text: ["13"] } } });

/** Merge Tailwind classes so a later class wins over an earlier one it conflicts with. */
export function cn(...inputs) {
    return twMerge(clsx(inputs));
}

/** Avatar initials: "Swarup Saha" -> "SS". Two at most, so the square never overflows. */
export function initials(name) {
    const letters = (name ?? "")
        .split(" ")
        .filter(Boolean)
        .slice(0, 2)
        .map((word) => word[0].toUpperCase())
        .join("");

    // An avatar with nothing in it reads as a broken image rather than a missing name.
    return letters || "?";
}

export const MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

/** Marks a role still in progress; stored in `end` rather than as a null. */
export const PRESENT = "Present";

/** "Mar 2021" -> { month: "Mar", year: "2021" }. A bare year keeps the month empty. */
export function splitMonthYear(value) {
    const parts = (value ?? "").trim().split(/\s+/);
    if (parts.length === 2 && MONTHS.includes(parts[0])) {
        return { month: parts[0], year: parts[1] };
    }
    if (parts.length === 1 && /^\d{4}$/.test(parts[0])) {
        return { month: "", year: parts[0] };
    }
    return { month: "", year: "" };
}

export function joinMonthYear(month, year) {
    const y = (year ?? "").trim();
    if (!y) return "";
    return month ? `${month} ${y}` : y;
}

/** "5m ago", "3h ago", "12d ago", then a date after a month. Null for no timestamp. */
export function ago(timestamp) {
    if (!timestamp) return null;
    const minutes = Math.round((Date.now() - new Date(timestamp).getTime()) / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return `${minutes}m ago`;
    if (minutes < 60 * 24) return `${Math.round(minutes / 60)}h ago`;
    if (minutes < 60 * 24 * 30) return `${Math.round(minutes / (60 * 24))}d ago`;
    return new Date(timestamp).toLocaleDateString(undefined, { dateStyle: "medium" });
}

// How the server's enum values read on screen, in one place so every page says the same.
export const SOURCE_LABEL = {
    career_page: "Career page",
    linkedin: "LinkedIn",
    indeed: "Indeed",
    naukri: "Naukri",
    serpapi: "Google",
};
/** Where a job came from. Open search jobs are career-page jobs of a company you never listed. */
export const sourceLabel = (job) =>
    job.openSearch ? "Open search" : (SOURCE_LABEL[job.source] ?? job.source);
export const JOB_TYPE_LABEL = {
    full_time: "Full-time",
    contract: "Contract",
    part_time: "Part-time",
    internship: "Internship",
};
export const WORK_MODE_LABEL = { on_site: "On-site", hybrid: "Hybrid", remote: "Remote" };
