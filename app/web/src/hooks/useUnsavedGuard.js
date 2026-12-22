"use client";

import { useEffect } from "react";

// shortcut: covers reload and tab close only. The App Router exposes no way to cancel an
// in-app <Link> navigation; guarding that needs a Link wrapper, worth it if edits get lost.
export function useUnsavedGuard(dirty) {
    useEffect(() => {
        if (!dirty) return;
        const warn = (event) => {
            event.preventDefault();
            event.returnValue = "";
        };
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [dirty]);
}
