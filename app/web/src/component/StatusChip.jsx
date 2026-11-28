import { cn } from "@/util/helper";

/** Variants come from the $statuses map in style/globals.scss. `variant` is the map key
 * when the label alone would not make one, e.g. "No response" → "no_response". */
export function StatusChip({ status, variant }) {
  return (
    <span className={cn("status-chip", `status-chip--${variant ?? status.toLowerCase()}`)}>
      {status}
    </span>
  );
}
