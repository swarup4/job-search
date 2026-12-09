import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { beforeEach, describe, expect, it, vi } from "vitest";

import { FILLED_CLASS } from "@/features/fieldFill/highlight";

import { fakeChrome } from "./support/chrome";
import { html, setUrl } from "./support/dom";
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

// Wizard steps move on with buttons that are not submit buttons, so the submit checks
// above cannot see them. Every control marked `data-step` is one a person must press.
const WIZARDS: [string, string, string][] = [
    [
        "workday",
        "https://acme.wd5.myworkdayjobs.com/en-US/careers/job/Pune/Engineer_R1/apply",
        `<div data-automation-id="applyFlowPage">
            <label for="wd-first">First Name</label><input id="wd-first" data-automation-id="legalNameSection_firstName">
            <label for="wd-email">Email Address</label><input id="wd-email" data-automation-id="email">
            <label for="wd-why">Why this role?</label><input id="wd-why">
            <button data-step data-automation-id="pageFooterBackButton" type="button">Back</button>
            <button data-step data-automation-id="bottom-navigation-next-button">Save and Continue</button>
        </div>`,
    ],
    [
        "linkedin",
        "https://www.linkedin.com/jobs/view/4001/",
        `<div class="jobs-easy-apply-modal" role="dialog">
            <form>
                <label for="li-phone">Mobile phone number</label><input id="li-phone">
                <label for="li-why">Why this role?</label><input id="li-why">
                <button data-step type="button" aria-label="Dismiss">×</button>
                <button data-step type="button" aria-label="Continue to next step">Next</button>
                <button data-step type="button" aria-label="Review your application">Review</button>
                <button data-step type="button" aria-label="Submit application">Submit application</button>
            </form>
        </div>`,
    ],
    [
        "greenhouse",
        "https://boards.greenhouse.io/examplecorp/jobs/4001",
        `<div id="application_form">
            <label for="first_name">First Name</label><input id="first_name" name="job_application[first_name]">
            <label for="email">Email</label><input id="email" name="job_application[email]">
            <label for="gh-why">Why this role?</label><input id="gh-why">
            <input data-step type="button" id="submit_app" value="Submit Application">
        </div>`,
    ],
    [
        "lever",
        "https://jobs.lever.co/examplecorp/4001/apply",
        `<form action="/examplecorp/4001/apply" method="post">
            <label for="lv-name">Full name</label><input id="lv-name" name="name">
            <label for="lv-email">Email</label><input id="lv-email" name="email">
            <label for="lv-why">Why this role?</label><input id="lv-why">
            <button data-step type="button" class="template-btn-submit">Submit application</button>
        </form>`,
    ],
];

describe("runtime guardrail: no step of a wizard is pressed for you (P10-05, FR-5.3)", () => {
    let content: typeof import("@/content");

    beforeEach(async () => {
        delete window.__jobpilotLoaded;
        vi.resetModules();
        content = await import("@/content");
    });

    it.each(WIZARDS)("%s: filling and answering presses no Next, Review or Submit", async (platform, url, page) => {
        setUrl(url);
        html(page);
        const pressed: string[] = [];
        for (const control of document.querySelectorAll<HTMLElement>("[data-step]")) {
            control.addEventListener("click", () => pressed.push(control.textContent || control.getAttribute("value") || ""));
        }
        let submits = 0;
        document.addEventListener("submit", (event) => {
            submits += 1;
            event.preventDefault();
        });

        const result = await content.runFill(makeFillData({ applicant: makeApplicant() }));
        expect(result.filled.length, platform).toBeGreaterThan(0);
        expect(result.pending.map((question) => question.question)).toContain("Why this role?");
        await content.runAnswers(
            result.pending.map((question) => ({ selector: question.selector, question: question.question, value: "Because" })),
        );

        expect(pressed).toEqual([]);
        expect(submits).toBe(0);
    });
});

describe("runtime guardrail: only the user's own click marks it applied (P10-05, NFR-7)", () => {
    let content: typeof import("@/content");

    beforeEach(async () => {
        delete window.__jobpilotLoaded;
        vi.resetModules();
        content = await import("@/content");
    });

    function confirmations(): unknown[] {
        return fakeChrome()
            .runtime.sendMessage.mock.calls.map(([message]) => message)
            .filter((message) => (message as { type?: string }).type === "confirmTabSubmitted");
    }

    it("a tracked fill and its answers send no submit confirmation", async () => {
        html(FORM);
        const result = await content.runFill(makeFillData({ applicant: makeApplicant(), tracked: true }));
        await content.runAnswers(
            result.pending.map((question) => ({ selector: question.selector, question: question.question, value: "Because" })),
        );

        expect(confirmations()).toEqual([]);
    });

    it("pressing \"I submitted this\" in the panel sends exactly one", async () => {
        html(FORM);
        await content.runFill(makeFillData({ applicant: makeApplicant(), tracked: true }));
        const panel = document.getElementById("jobpilot-panel-host")?.shadowRoot;
        const confirm = [...(panel?.querySelectorAll("button") ?? [])].find((button) => button.textContent === "I submitted this");
        if (!confirm) throw new Error("no confirmation button in the panel");

        expect(confirmations()).toEqual([]);
        confirm.click();
        await vi.waitFor(() => expect(confirmations()).toEqual([{ type: "confirmTabSubmitted" }]));
    });
});

describe("static guardrails: what may click, and what may say applied (P10-05)", () => {
    it("only fill.ts clicks anything, and only fields, comboboxes and their options", () => {
        const fill = join("src", "features", "fieldFill", "fill.ts");
        expect(offenders(/\.click\s*\(/)).toEqual([fill]);
        const clicks = readFileSync(join(ROOT, fill), "utf8").match(/\w+\.click\s*\(/g);
        expect(clicks).toEqual(["radio.click(", "el.click(", "el.click(", "option.click("]);
    });

    it("\"applied\" is sent only by the two handlers for the user's confirmation", () => {
        const background = join("src", "background.ts");
        // types.ts names it in the ApplicationStatus union, which sends nothing.
        expect(offenders(/['"`]applied['"`]/)).toEqual([background, join("src", "shared", "types.ts")]);
        expect(offenders(/\bsetStatus\s*\(/).sort()).toEqual([background, join("src", "shared", "api.ts")].sort());

        const text = readFileSync(join(ROOT, background), "utf8");
        expect(text.match(/['"`]applied['"`]/g)).toHaveLength(2);
        for (const handler of ["confirmSubmitted:", "confirmTabSubmitted:"]) {
            const start = text.indexOf(handler);
            expect(start, handler).toBeGreaterThan(-1);
            expect(text.slice(start, start + 600)).toMatch(/['"`]applied['"`]/);
        }
    });
});
