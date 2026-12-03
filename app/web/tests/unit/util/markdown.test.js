import { describe, expect, it } from "vitest";

import { renderMarkdown } from "@/util/markdown";

describe("renderMarkdown", () => {
    it("renders headings, emphasis and lists", () => {
        const html = renderMarkdown("# Role\n\n**Must** have:\n\n- Python\n- Go");
        expect(html).toContain("<h1>Role</h1>");
        expect(html).toContain("<strong>Must</strong>");
        expect(html).toContain("<li>Python</li>");
        expect(html).toContain("<li>Go</li>");
    });

    it.each([[null], [undefined], [""]])("renders %j as an empty string", (input) => {
        expect(renderMarkdown(input)).toBe("");
    });

    it("escapes raw HTML instead of passing it through", () => {
        const html = renderMarkdown('<script>alert(1)</script><img src=x onerror="alert(2)">');
        expect(html).not.toContain("<script>");
        expect(html).not.toContain("<img");
        expect(html).toContain("&lt;script&gt;");
    });

    it("opens links in a new tab without an opener reference", () => {
        const html = renderMarkdown("[apply](https://example.com/jobs/1)");
        expect(html).toContain('href="https://example.com/jobs/1"');
        expect(html).toContain('target="_blank"');
        expect(html).toContain('rel="noopener noreferrer"');
    });

    it("linkifies bare URLs with the same attributes", () => {
        const html = renderMarkdown("See https://example.com for details");
        expect(html).toMatch(/<a href="https:\/\/example\.com"[^>]*target="_blank"/);
    });

    it.each([
        ["[x](javascript:alert(1))"],
        ["[x](data:text/html;base64,PHNjcmlwdD4=)"],
        ["[x](JAVASCRIPT:alert(1))"],
    ])("refuses dangerous link %s", (source) => {
        const html = renderMarkdown(source);
        expect(html).not.toMatch(/href="(javascript|data):/i);
        expect(html).not.toContain("<a");
    });
});
