import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { beforeEach, describe, expect, it, vi } from "vitest";

import { FILLED_CLASS } from "@/features/fieldFill/highlight";

import { html } from "./support/dom";
import { makeApplicant, makeEntry, makeFillData } from "./support/fixtures";

const ROOT = join(import.meta.dirname, "..");
const SRC = join(ROOT, "src");

function walk(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name);
        return statSync(path).isDirectory() ? walk(path) : [path];
    });
}

const SOURCES = walk(SRC).map((path) => ({ path: relative(ROOT, path), text: readFileSync(path, "utf8") }));

function offenders(pattern: RegExp): string[] {
    return SOURCES.filter((file) => pattern.test(file.text)).map((file) => file.path);
}

describe("static guardrails over src/ (FR-5.3, NFR-7, FR-5.5)", () => {
    it("actually scans the source tree", () => {
        expect(SOURCES.length).toBeGreaterThan(20);
        expect(SOURCES.map((file) => file.path)).toContain(join("src", "content.ts"));
    });

    it("never calls form.submit()", () => {
        expect(offenders(/\.submit\s*\(/)).toEqual([]);
    });

    it("never calls requestSubmit", () => {
        expect(offenders(/requestSubmit/)).toEqual([]);
    });

    it("never constructs or dispatches a submit event", () => {
        expect(offenders(/\bSubmitEvent\b/)).toEqual([]);
        expect(offenders(/new\s+(?:Event|CustomEvent)\s*\(\s*['"`]submit['"`]/)).toEqual([]);
        // fill.ts dispatches through a `dispatch(el, ...names)` helper.
        expect(offenders(/\bdispatch\w*\s*\([^)]*['"`]submit['"`]/)).toEqual([]);
    });

    it("never synthesizes an Enter keypress", () => {
        expect(offenders(/\b(?:key|code)\s*:\s*['"`](?:Enter|NumpadEnter)['"`]/)).toEqual([]);
        expect(offenders(/\b(?:keyCode|which|charCode)\s*:\s*13\b/)).toEqual([]);
        expect(offenders(/new\s+KeyboardEvent\s*\(/)).toEqual([]);
    });

    // FR-5.5 makes the DataTransfer resume attach the one sanctioned file write; keep it in attachFile.
    it("confines file-input writes to fill.ts's resume attach", () => {
        const fill = join("src", "features", "fieldFill", "fill.ts");
        expect(offenders(/\bDataTransfer\b/)).toEqual([fill]);
        expect(offenders(/\.files\s*=(?!=)/)).toEqual([fill]);
    });

    it("manifest asks for no <all_urls> and no wildcard host", () => {
        const manifest = JSON.parse(readFileSync(join(ROOT, "public", "manifest.json"), "utf8")) as {
            host_permissions?: string[];
            content_scripts?: { matches: string[] }[];
        };
        const hosts = manifest.host_permissions ?? [];
        expect(hosts).not.toContain("<all_urls>");
        for (const host of hosts) {
            expect(host).toMatch(/^http:\/\/(127\.0\.0\.1|localhost):\d+\/\*$/);
        }
        const matches = (manifest.content_scripts ?? []).flatMap((script) => script.matches);
        expect(matches).not.toContain("<all_urls>");
        expect(matches.filter((match) => /^\*:\/\/\*\/|^https?:\/\/\*\/\*$/.test(match))).toEqual([]);
        expect(readFileSync(join(ROOT, "public", "manifest.json"), "utf8")).not.toContain("<all_urls>");
    });
});

const FORM = `
<form id="apply" action="/apply" method="post">
    <label for="first">First name</label><input id="first">
    <label for="last">Last name</label><input id="last">
    <label for="email">Email</label><input id="email" type="email">
    <label for="phone">Phone</label><input id="phone">
    <label for="why">Why do you want to work here?</label><input id="why">
    <label for="auth">Are you legally authorized to work here?</label>
    <select id="auth"><option value="">Select</option><option>Yes</option><option>No</option></select>
    <fieldset><legend>Are you willing to relocate?</legend>
        <label><input type="radio" name="relo" value="1"> Yes</label>
        <label><input type="radio" name="relo" value="0"> No</label>
    </fieldset>
    <label><input type="checkbox" id="terms"> I agree to the terms</label>
    <label for="country">Country</label>
    <button id="country" aria-haspopup="listbox">Choose country</button>
    <label for="resume">Resume</label><input id="resume" type="file" name="resume">
    <button id="submit-btn" type="submit">Submit application</button>
    <input id="submit-input" type="submit" value="Send">
    <button id="default-btn">Apply now</button>
</form>`;

interface Watch {
    submits: number;
    submitClicks: string[];
    enterKeys: number;
    submitSpy: ReturnType<typeof vi.spyOn>;
    requestSubmitSpy: ReturnType<typeof vi.spyOn>;
}

function watch(): Watch {
    const state: Watch = {
        submits: 0,
        submitClicks: [],
        enterKeys: 0,
        submitSpy: vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(() => undefined),
        requestSubmitSpy: vi.spyOn(HTMLFormElement.prototype, "requestSubmit").mockImplementation(() => undefined),
    };

    const form = document.getElementById("apply");
    form?.addEventListener("submit", (event) => {
        state.submits += 1;
        event.preventDefault();
    });
    for (const control of document.querySelectorAll<HTMLElement>("button, input[type='submit']")) {
        control.addEventListener("click", (event) => {
            const isSubmit =
                (control instanceof HTMLButtonElement && control.type === "submit") ||
                (control instanceof HTMLInputElement && control.type === "submit");
            if (isSubmit) state.submitClicks.push(control.id);
            event.preventDefault();
        });
    }
    document.addEventListener(
        "keydown",
        (event) => {
            if (event.key === "Enter" || event.keyCode === 13) state.enterKeys += 1;
        },
        true,
    );
    return state;
}

function expectNothingSubmitted(state: Watch): void {
    expect(state.submits).toBe(0);
    expect(state.submitClicks).toEqual([]);
    expect(state.enterKeys).toBe(0);
    expect(state.submitSpy).not.toHaveBeenCalled();
    expect(state.requestSubmitSpy).not.toHaveBeenCalled();
}

const RESUME = { name: "resume.pdf", base64: btoa("%PDF-1.4 fake") };

describe("runtime guardrail: the full fill path never submits (FR-5.3, NFR-7)", () => {
    let content: typeof import("@/content");

    beforeEach(async () => {
        delete window.__jobpilotLoaded;
        vi.resetModules();
        content = await import("@/content");
    });

    it("fills, answers and confirms without a single submit, submit click or Enter", async () => {
        html(FORM);
        const state = watch();

        const result = await content.runFill(
            makeFillData({
                applicant: makeApplicant(),
                answerBank: [makeEntry({ key: "terms", question: "I agree to the terms", answer: "Yes" })],
                resume: RESUME,
                tracked: true,
            }),
        );
        expect(result.filled.length).toBeGreaterThan(4);
        for (const fill of result.filled) {
            expect(document.querySelector(fill.selector)?.classList.contains(FILLED_CLASS), fill.selector).toBe(true);
        }

        // The pending question goes through the user-answer path, and then the
        // panel's own buttons, which are the only other code that clicks.
        await content.runAnswers(
            result.pending.map((question) => ({ selector: question.selector, question: question.question, value: "Because" })),
        );
        const panel = document.getElementById("jobpilot-panel-host")?.shadowRoot;
        for (const button of panel?.querySelectorAll("button") ?? []) button.click();
        await vi.waitFor(() => expect(document.getElementById("jobpilot-panel-host")).toBeNull());

        expectNothingSubmitted(state);
        expect((document.getElementById("resume") as HTMLInputElement).files).toHaveLength(0);
        expect((document.getElementById("first") as HTMLInputElement).value).toBe("Test");
    });

    it("never clicks a typeless <button> posing as a dropdown", async () => {
        html(FORM);
        const state = watch();
        const clicked = vi.fn();
        document.getElementById("country")?.addEventListener("click", clicked);

        await content.runFill(makeFillData({ applicant: makeApplicant({ address: { ...makeApplicant().address, country: "Testland" } }) }));
        expect(clicked).not.toHaveBeenCalled();
        expectNothingSubmitted(state);
    });

    it.each([
        ["is a typeless <button>", `<button role="option">Testland</button>`],
        ["sits inside a submit button", `<button type="submit"><span role="option">Testland</span></button>`],
    ])("never clicks a dropdown option that %s", async (_, option) => {
        html(`
<form id="apply" action="/apply" method="post">
    <label for="country">Country</label>
    <input id="country" role="combobox" aria-controls="country-list">
    <div id="country-list" role="listbox">${option}</div>
</form>`);
        const state = watch();
        const clicked = vi.fn();
        document.querySelector("[role='option']")?.addEventListener("click", clicked);

        await content.runFill(makeFillData({ applicant: makeApplicant({ address: { ...makeApplicant().address, country: "Testland" } }) }));
        expect(clicked).not.toHaveBeenCalled();
        expectNothingSubmitted(state);
    });

    describe("resume attach (FR-5.5)", () => {
        // jsdom has no DataTransfer; this mirrors the shape Chrome's has.
        class ChromeLikeDataTransfer {
            private readonly list: File[] = [];
            readonly items = { add: (file: File): void => void this.list.push(file) };
            get files(): File[] {
                return [...this.list];
            }
        }

        function recordFiles(input: HTMLInputElement): unknown[] {
            const assigned: unknown[] = [];
            const original = input.files;
            Object.defineProperty(input, "files", {
                configurable: true,
                get: () => assigned.at(-1) ?? original,
                set: (value: unknown) => void assigned.push(value),
            });
            return assigned;
        }

        it("attaches the resume to the file input without submitting", async () => {
            vi.stubGlobal("DataTransfer", ChromeLikeDataTransfer);
            html(FORM);
            const state = watch();
            const assigned = recordFiles(document.getElementById("resume") as HTMLInputElement);

            const result = await content.runFill(makeFillData({ resume: RESUME }));

            expect(result.resumeAttached).toBe(true);
            expect(assigned).toHaveLength(1);
            expect(assigned[0]).toEqual([expect.objectContaining({ name: RESUME.name, type: "application/pdf" })]);
            expectNothingSubmitted(state);
        });

        it("touches no file input when there is no resume", async () => {
            vi.stubGlobal("DataTransfer", ChromeLikeDataTransfer);
            html(FORM);
            const assigned = recordFiles(document.getElementById("resume") as HTMLInputElement);

            const result = await content.runFill(makeFillData({ resume: null }));

            expect(assigned).toEqual([]);
            expect(result.resumeAttached).toBe(false);
        });
    });
});
