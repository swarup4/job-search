import { Ban, CalendarClock, CircleOff } from "lucide-react";

import { cn } from "@/util/helper";

// Inside this many days, a deadline is shown as something to act on.
const SOON_DAYS = 7;
const DAY_MS = 24 * 60 * 60 * 1000;

/**
 * In place of the score ring, for a job that failed a gate and was never compared with
 * your resume. A 0% ring would read as a terrible match, which it is not.
 */
export function SetAside({ size = "md" }) {
    return (
        <span
            className={cn(
                "inline-flex shrink-0 items-center gap-1 rounded-sm bg-secondary font-medium text-muted-foreground",
                size === "lg" ? "px-2.5 py-1.5 text-[13px]" : "px-2 py-1 text-[11.5px]"
            )}
        >
            <Ban className={size === "lg" ? "size-[14px]" : "size-[12px]"} />
            Set aside
        </span>
    );
}

/** "Apply by 15 Dec": amber inside a week, struck through once it has passed. */
export function DeadlineBadge({ deadlineAt }) {
    if (!deadlineAt) return null;
    const due = new Date(deadlineAt);
    const days = Math.ceil((due.getTime() - Date.now()) / DAY_MS);
    const label = due.toLocaleDateString(undefined, { day: "numeric", month: "short" });
    const passed = days < 0;
    const soon = !passed && days <= SOON_DAYS;

    return (
        <span
            className={cn(
                "inline-flex items-center gap-1 rounded-sm px-2 py-1 text-[11.5px] font-medium",
                soon ? "bg-attention text-attention-ink" : "bg-secondary text-muted-foreground"
            )}
        >
            <CalendarClock className="size-[12px] shrink-0" />
            {passed ? <span className="line-through">Apply by {label}</span> : `Apply by ${label}`}
        </span>
    );
}

/** The board stopped listing the posting. Shown only where an expired job still appears. */
export function ExpiredBadge({ expiredAt }) {
    if (!expiredAt) return null;
    return (
        <span className="inline-flex items-center gap-1 rounded-sm bg-risk px-2 py-1 text-[11.5px] font-medium text-risk-ink">
            <CircleOff className="size-[12px] shrink-0" />
            No longer listed
        </span>
    );
}
