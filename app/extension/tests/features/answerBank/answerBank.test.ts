import { describe, expect, it } from "vitest";

import { lookup } from "@/features/answerBank";
import { normalize } from "@/features/fieldFill/label";

import { makeEntry } from "../../support/fixtures";

describe("lookup", () => {
    const notice = makeEntry({ key: "notice_period", question: "What is your notice period?", answer: "Two weeks" });
    const salary = makeEntry({ key: "salary_expectation", question: "What is your current salary?", answer: "Prefer not to say" });

    it("matches the entry key against the canonical key exactly", () => {
        expect(lookup([salary, notice], normalize("When can you leave?"), "noticePeriod")).toEqual({ entry: notice, exact: true });
    });

    it("matches the entry key or question against the field key exactly", () => {
        expect(lookup([notice], "notice period", null)).toEqual({ entry: notice, exact: true });
        expect(lookup([notice], normalize("What is your notice period?"), null)).toEqual({ entry: notice, exact: true });
    });

    it("falls back to a fuzzy word-overlap match, flagged not exact", () => {
        expect(lookup([salary, notice], normalize("What is your notice period in days?"), null)).toEqual({ entry: notice, exact: false });
    });

    it("does not match a question that merely shares filler words", () => {
        expect(lookup([salary], normalize("What is your notice period in days?"), null)).toBeNull();
    });

    it("returns null for an empty bank", () => {
        expect(lookup([], "anything", "email")).toBeNull();
    });
});
