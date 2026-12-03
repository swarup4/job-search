import { describe, expect, it } from "vitest";

import { buildDocument, deriveHunks } from "@/util/resumeDoc";

const resume = (overrides = {}) => ({
    tex: "line one\nline two\nline three\n",
    changes: [],
    filePath: "/data/resumes/job-1/v2.tex",
    incorporated: ["python"],
    declined: ["rust"],
    ...overrides,
});

describe("buildDocument", () => {
    it("numbers every line from 1 and drops the trailing newline", () => {
        const doc = buildDocument(resume());
        expect(doc.lines).toEqual([
            { n: 1, text: "line one" },
            { n: 2, text: "line two" },
            { n: 3, text: "line three" },
        ]);
    });

    it("keeps a final line that has no trailing newline", () => {
        const doc = buildDocument(resume({ tex: "a\nb" }));
        expect(doc.lines.map((l) => l.text)).toEqual(["a", "b"]);
    });

    it("drops only one trailing newline, keeping a deliberate blank last line", () => {
        const doc = buildDocument(resume({ tex: "a\n\n" }));
        expect(doc.lines.map((l) => l.text)).toEqual(["a", ""]);
    });

    it("marks changed lines and carries what they replaced", () => {
        const doc = buildDocument(
            resume({ changes: [{ lineNo: 2, previous: "old two" }, { lineNo: 3, previous: null }] })
        );
        expect(doc.lines[0]).toEqual({ n: 1, text: "line one" });
        expect(doc.lines[1]).toEqual({ n: 2, text: "line two", add: true, was: "old two" });
        expect(doc.lines[2]).toEqual({ n: 3, text: "line three", add: true, was: null });
        expect(doc.added).toBe(2);
        // A line with no previous version is an addition, not a replacement.
        expect(doc.removed).toBe(1);
    });

    it("ignores a change pointing past the end of the file", () => {
        const doc = buildDocument(resume({ changes: [{ lineNo: 99, previous: "x" }] }));
        expect(doc.added).toBe(0);
        expect(doc.removed).toBe(0);
    });

    it("exposes the file name, path and keyword lists", () => {
        const doc = buildDocument(resume());
        expect(doc.file).toBe("v2.tex");
        expect(doc.filePath).toBe("/data/resumes/job-1/v2.tex");
        expect(doc.incorporated).toEqual(["python"]);
        expect(doc.declined).toEqual(["rust"]);
    });

    it("uses the whole path as the file name when there is no slash", () => {
        expect(buildDocument(resume({ filePath: "resume.tex" })).file).toBe("resume.tex");
    });
});

describe("deriveHunks", () => {
    const lines = (count, added = []) =>
        Array.from({ length: count }, (_, i) =>
            added.includes(i + 1) ? { n: i + 1, text: `l${i + 1}`, add: true } : { n: i + 1, text: `l${i + 1}` }
        );

    it("is empty when nothing changed", () => {
        expect(deriveHunks(lines(10))).toEqual([]);
    });

    it("keeps three lines of context either side by default", () => {
        const hunks = deriveHunks(lines(20, [10]));
        expect(hunks.map((h) => h.n)).toEqual([7, 8, 9, 10, 11, 12, 13]);
    });

    it("clamps context at the start and end of the file", () => {
        expect(deriveHunks(lines(5, [1])).map((h) => h.n)).toEqual([1, 2, 3, 4]);
        expect(deriveHunks(lines(5, [5])).map((h) => h.n)).toEqual([2, 3, 4, 5]);
    });

    it("merges overlapping context into one hunk", () => {
        const hunks = deriveHunks(lines(20, [5, 9]));
        expect(hunks.some((h) => h.gap)).toBe(false);
        expect(hunks.map((h) => h.n)).toEqual([2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
    });

    it("puts a gap marker between separate hunks", () => {
        const hunks = deriveHunks(lines(30, [3, 20]), 1);
        expect(hunks).toEqual([
            { n: 2, text: "l2" },
            { n: 3, text: "l3", add: true },
            { n: 4, text: "l4" },
            { gap: true },
            { n: 19, text: "l19" },
            { n: 20, text: "l20", add: true },
            { n: 21, text: "l21" },
        ]);
    });

    it("does not add a gap when hunks are exactly adjacent", () => {
        const hunks = deriveHunks(lines(10, [2, 5]), 1);
        expect(hunks.map((h) => h.n)).toEqual([1, 2, 3, 4, 5, 6]);
    });

    it("supports zero context", () => {
        expect(deriveHunks(lines(10, [2, 3, 7]), 0)).toEqual([
            { n: 2, text: "l2", add: true },
            { n: 3, text: "l3", add: true },
            { gap: true },
            { n: 7, text: "l7", add: true },
        ]);
    });
});
