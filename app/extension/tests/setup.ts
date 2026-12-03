import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

import { installChrome } from "./support/chrome";
import { DEFAULT_URL, setUrl } from "./support/dom";

beforeEach(() => {
    installChrome();
});

afterEach(() => {
    cleanup();
    document.body.innerHTML = "";
    document.head.innerHTML = "";
    document.documentElement.removeAttribute("style");
    document.getElementById("jobpilot-panel-host")?.remove();
    if (location.href !== DEFAULT_URL) setUrl(DEFAULT_URL);
});
