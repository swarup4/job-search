import { describe, expect, it } from "vitest";

import { capturePage } from "@/features/capture";
import { MAX_MARKDOWN } from "@/shared/config";

import { html, setUrl } from "../../support/dom";

const filler = (words: number): string => Array.from({ length: words }, (_, i) => `word${i}`).join(" ");

describe("capturePage", () => {
    it("captures <main> as markdown with absolute links, dropping scripts, forms and images", () => {
        setUrl("https://careers.example.com/jobs/42");
        document.title = "Platform Engineer — Example Corp";
        html(`
            <nav><a href="/">Home</a></nav>
            <main>
                <h1>Platform Engineer</h1>
                <h2>Responsibilities</h2>
                <ul><li>Build services</li><li>${filler(60)}</li></ul>
                <p>Apply <a href="/jobs/42/apply#form">here</a> or <a href="mailto:jobs@example.com">email</a>.</p>
                <img src="data:image/png;base64,AAAA" alt="Example Corp logo">
                <script>window.evil = 1</script>
                <form><input name="q"><button>Search</button></form>
            </main>
            <footer>${filler(10)}</footer>`);

        const payload = capturePage();
        expect(payload.url).toBe("https://careers.example.com/jobs/42");
        expect(payload.pageTitle).toBe("Platform Engineer — Example Corp");
        expect(payload.region).toBe("main");
        expect(payload.markdown).toContain("# Platform Engineer");
        expect(payload.markdown).toMatch(/^-\s+Build services$/m);
        expect(payload.markdown).toContain("(https://careers.example.com/jobs/42/apply#form)");
        expect(payload.markdown).not.toMatch(/evil|logo|Search|<input/);
        expect(payload.markdown).not.toContain("Home");
        expect(payload.links).toEqual(["https://careers.example.com/jobs/42/apply"]);
        expect(payload.textLength).toBeGreaterThan(300);
    });

    it("falls back to a heuristic region and strips related-job furniture", () => {
        setUrl("https://careers.example.com/jobs/7");
        html(`
            <div id="page">
                <div class="posting">
                    <h1>Data Engineer</h1>
                    <p>About the role. Qualifications: ${filler(80)}</p>
                </div>
                <div class="related-jobs"><a href="/jobs/8">Other job</a> ${filler(5)}</div>
            </div>
            <div class="sidebar">${filler(20)}</div>`);

        const payload = capturePage();
        expect(payload.region).toBe("heuristic");
        expect(payload.markdown).toContain("Data Engineer");
        expect(payload.markdown).not.toContain("Other job");
    });

    it("says 'body' when no region holds enough text", () => {
        html(`<div><p>Short page</p></div>`);
        const payload = capturePage();
        expect(payload.region).toBe("body");
        expect(payload.markdown).toBe("Short page");
    });

    it("refuses an empty page", () => {
        html(`<script>1</script>`);
        expect(() => capturePage()).toThrow(/no readable content/);
    });

    it("refuses rather than truncates an oversized page", () => {
        html(`<main><p>${"x".repeat(MAX_MARKDOWN + 10)}</p></main>`);
        expect(() => capturePage()).toThrow(/too large to capture/);
    });
});
