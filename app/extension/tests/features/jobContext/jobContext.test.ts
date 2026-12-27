import { describe, expect, it } from "vitest";

import { matchApplication, platformFor } from "@/features/jobContext";

import { makeApplication } from "../../support/fixtures";

describe("platformFor", () => {
    it.each([
        ["https://jobs.lever.co/examplecorp/1", "lever"],
        ["https://boards.greenhouse.io/examplecorp/jobs/1", "greenhouse"],
        ["https://examplecorp.wd5.myworkdayjobs.com/x", "workday"],
        ["https://www.linkedin.com/jobs/view/1", "linkedin_easy_apply"],
        ["https://careers.example.com/", "other"],
        ["https://notlinkedin.com/jobs/view/1", "other"],
        ["https://evilgreenhouse.io/apply", "other"],
        ["https://myworkdayjobs.com.evil.example/x", "other"],
        ["not a url", "other"],
        ["", "other"],
    ])("%s → %s", (url, platform) => {
        expect(platformFor(url)).toBe(platform);
    });
});

describe("matchApplication", () => {
    const posting = makeApplication({ id: "a", applyUrl: "https://boards.greenhouse.io/examplecorp/jobs/4001" });
    const other = makeApplication({ id: "b", applyUrl: "https://boards.greenhouse.io/examplecorp/jobs/4002" });
    const unlinked = makeApplication({ id: "c", applyUrl: null });
    const staged = [unlinked, other, posting];

    it("tells postings apart when only the query names them", () => {
        const embedded = makeApplication({ id: "e", applyUrl: "https://example.com/careers?gh_jid=4001" });
        expect(matchApplication("https://example.com/careers?gh_jid=4002", [embedded])).toBeNull();
        expect(matchApplication("https://example.com/careers?gh_jid=4001&utm_source=x", [embedded])?.id).toBe("e");
    });

    it("matches the exact URL", () => {
        expect(matchApplication("https://boards.greenhouse.io/examplecorp/jobs/4001", staged)?.id).toBe("a");
    });

    it("matches the same posting with a trailing slash, query, www. or deeper path", () => {
        expect(matchApplication("https://boards.greenhouse.io/examplecorp/jobs/4001/", staged)?.id).toBe("a");
        expect(matchApplication("https://boards.greenhouse.io/examplecorp/jobs/4001?gh_src=x", staged)?.id).toBe("a");
        expect(matchApplication("https://www.boards.greenhouse.io/examplecorp/jobs/4001", staged)?.id).toBe("a");
        expect(matchApplication("https://boards.greenhouse.io/examplecorp/jobs/4001/apply", staged)?.id).toBe("a");
    });

    it("matches by posting id when the path shape differs", () => {
        const lever = makeApplication({ id: "l", applyUrl: "https://jobs.lever.co/examplecorp/abcd-1234" });
        expect(matchApplication("https://jobs.lever.co/careers/abcd-1234/apply", [lever])?.id).toBe("l");
    });

    it("never matches a shallower page — the company's job list is not the posting", () => {
        expect(matchApplication("https://boards.greenhouse.io/examplecorp", staged)).toBeNull();
    });

    it("never matches across hosts or on a short generic id", () => {
        expect(matchApplication("https://jobs.lever.co/examplecorp/jobs/4001", staged)).toBeNull();
        const short = makeApplication({ applyUrl: "https://example.com/a/12" });
        expect(matchApplication("https://example.com/b/12", [short])).toBeNull();
    });

    it("returns null for an unparseable tab URL or nothing staged", () => {
        expect(matchApplication("chrome://newtab", [])).toBeNull();
        expect(matchApplication("not a url", staged)).toBeNull();
    });
});
