import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, vi } from "vitest";

import { navigation } from "./next.js";

// jsdom has no modal dialog support; the app's Dialog calls these.
if (typeof HTMLDialogElement !== "undefined") {
    HTMLDialogElement.prototype.showModal ??= function showModal() {
        this.open = true;
    };
    HTMLDialogElement.prototype.close ??= function close() {
        this.open = false;
    };
}

vi.mock("next/navigation", async () => {
    const { navigation, router } = await import("./next.js");
    return {
        useRouter: () => router,
        useParams: () => navigation.params,
        useSearchParams: () => new URLSearchParams(navigation.search),
        usePathname: () => navigation.pathname,
    };
});

// The real Link needs the App Router's context; an anchor is all these tests look at.
vi.mock("next/link", () => ({
    default: ({ href, children, prefetch: _prefetch, ...rest }) => createElement("a", { href, ...rest }, children),
}));

afterEach(() => {
    cleanup();
    sessionStorage.clear();
    navigation.params = {};
    navigation.search = "";
    navigation.pathname = "/";
});
