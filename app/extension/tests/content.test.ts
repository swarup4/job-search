import { beforeEach, describe, expect, it, vi } from "vitest";

import { FILLED_CLASS, PENDING_CLASS } from "@/features/fieldFill/highlight";
import type { FrameResult } from "@/shared/messages";

import { deliver, fakeChrome } from "./support/chrome";
import { byId, html, setUrl } from "./support/dom";
import { makeEntry, makeFillData, makeProfile } from "./support/fixtures";

type Content = typeof import("@/content");
let content: Content;

const FORM = `
<form id="apply">
    <label for="first">First name</label><input id="first" name="first">
    <label for="last">Last name</label><input id="last" name="last">
    <label for="email">Email</label><input id="email" type="email" value="kept@example.com">
    <label for="phone">Phone</label><input id="phone">
    <label for="notice">Notice period</label><input id="notice">
    <label for="why">Why do you want to work here?</label><textarea id="why"></textarea>
    <label for="auth">Are you legally authorized to work here?</label>
    <select id="auth"><option value="">Select</option><option value="y">Yes</option><option value="n">No</option></select>
    <fieldset><legend>Are you willing to relocate?</legend>
        <label><input type="radio" name="relo" value="1"> Yes</label>
        <label><input type="radio" name="relo" value="0"> No</label>
    </fieldset>
    <label for="resume">Resume</label><input id="resume" type="file" name="resume">
    <button type="submit">Submit application</button>
</form>`;

function panelText(): string {
    return document.getElementById("jobpilot-panel-host")?.shadowRoot?.textContent ?? "";
}

async function load(): Promise<Content> {
    delete window.__jobpilotLoaded;
    vi.resetModules();
    return import("@/content");
}

beforeEach(async () => {
    content = await load();
});

describe("registration", () => {
    it("registers one listener and guards against a second injection in the same frame", async () => {
        expect(fakeChrome().runtime.onMessage.listeners).toHaveLength(1);
        vi.resetModules();
        await import("@/content");
        expect(fakeChrome().runtime.onMessage.listeners).toHaveLength(1);
    });
});

describe("runFill", () => {
    it("fills what the profile answers, highlights every fill, and leaves the rest pending", async () => {
        html(FORM);
        const result = await content.runFill(makeFillData());

        expect(result.platform).toBe("other");
        expect(result.blocked).toBeNull();
        expect(result.filled.map((fill) => [fill.label, fill.value, fill.source])).toEqual([
            ["First name", "Test", "profile"],
            ["Last name", "Applicant", "profile"],
            ["Phone", "+1 555 0100", "profile"],
            ["Notice period", "30 days", "profile"],
            ["Are you legally authorized to work here?", "Yes", "profile"],
            ["Are you willing to relocate?", "Yes", "profile"],
        ]);
        expect(result.pending.map((question) => question.question)).toEqual(["Why do you want to work here?"]);

        expect(byId<HTMLInputElement>("first").value).toBe("Test");
        expect(byId<HTMLSelectElement>("auth").value).toBe("y");
        expect(byId<HTMLInputElement>("email").value).toBe("kept@example.com");
        expect(byId("why")).toHaveClass(PENDING_CLASS);
    });

    it("FR-5.4: every field reported as filled is visibly marked", async () => {
        html(FORM);
        const result = await content.runFill(makeFillData());
        expect(result.filled.length).toBeGreaterThan(0);
        for (const fill of result.filled) {
            expect(fill.highlighted).toBe(true);
            const el = document.querySelector(fill.selector);
            expect(el, fill.selector).not.toBeNull();
            expect(el?.classList.contains(FILLED_CLASS) || el?.parentElement?.classList.contains(FILLED_CLASS)).toBe(true);
        }
    });

    it("uses the answer bank and reports its source", async () => {
        html(FORM);
        const result = await content.runFill(
            makeFillData({ answerBank: [makeEntry({ key: "why_here", question: "Why do you want to work here?", answer: "The mission" })] }),
        );
        expect(result.filled.find((fill) => fill.label === "Why do you want to work here?")).toMatchObject({
            value: "The mission",
            source: "answer_bank",
        });
        expect(result.pending).toEqual([]);
    });

    it("says it is the tailored resume that is missing on a tracked fill", async () => {
        html(FORM);
        const result = await content.runFill(makeFillData({ resume: null, tracked: true }));
        expect(result.resumeHint).toMatch(/tailored resume/);
    });

    it("leaves the resume to the user when there is no base resume", async () => {
        html(FORM);
        const result = await content.runFill(makeFillData({ resume: null }));
        expect(result.resumeAttached).toBe(false);
        expect(result.resumeHint).toMatch(/attach one by hand/);
        expect(byId<HTMLInputElement>("resume").files).toHaveLength(0);
    });

    it("opens the review panel when there is something to review", async () => {
        html(FORM);
        await content.runFill(makeFillData());
        expect(panelText()).toContain("6 filled");
        expect(panelText()).toContain("1 need you");
    });

    it("reports a blocked adapter without touching the page", async () => {
        setUrl("https://www.linkedin.com/jobs/view/1");
        html(`<label for="p">Phone</label><input id="p">`);
        const result = await content.runFill(makeFillData());
        expect(result.blocked).toMatch(/Easy Apply/);
        expect(byId<HTMLInputElement>("p").value).toBe("");
    });

    it("scans only the adapter's root", async () => {
        setUrl("https://boards.greenhouse.io/examplecorp/jobs/1");
        html(`
            <form id="search"><label for="q">Full name</label><input id="q"></form>
            <div id="application_form"><label for="n">Full name</label><input id="n"></div>`);
        const result = await content.runFill(makeFillData());
        expect(result.platform).toBe("greenhouse");
        expect(byId<HTMLInputElement>("n").value).toBe("Test Applicant");
        expect(byId<HTMLInputElement>("q").value).toBe("");
    });
});

describe("runAnswers", () => {
    it("fills the user's answers by selector and records them as answeredByUser", async () => {
        html(FORM);
        await content.runFill(makeFillData());
        const result = await content.runAnswers([
            { selector: "#why", question: "Why do you want to work here?", value: "Mission" },
            { selector: "#gone", question: "Missing", value: "x" },
        ]);

        expect(byId<HTMLTextAreaElement>("why").value).toBe("Mission");
        expect(byId("why")).toHaveClass(FILLED_CLASS);
        expect(byId("why")).not.toHaveClass(PENDING_CLASS);
        expect(result.answered).toEqual([
            { selector: "#why", question: "Why do you want to work here?", answer: "Mission", answeredByUser: true },
        ]);
    });

    it("panel answers reach the worker as recordAnswers", async () => {
        html(FORM);
        await content.runFill(makeFillData({ tracked: true }));
        const root = document.getElementById("jobpilot-panel-host")?.shadowRoot;
        const textarea = root?.querySelector("textarea");
        const apply = Array.from(root?.querySelectorAll("button") ?? []).find((b) => b.textContent === "Fill answers");
        if (!textarea || !apply) throw new Error("panel incomplete");

        textarea.value = "Mission";
        apply.click();

        await vi.waitFor(() =>
            expect(fakeChrome().runtime.sendMessage).toHaveBeenCalledWith({
                type: "recordAnswers",
                answered: [
                    { selector: "#why", question: "Why do you want to work here?", answer: "Mission", answeredByUser: true },
                ],
            }),
        );
    });

    it("says so in the panel when the worker could not save the answers", async () => {
        html(FORM);
        await content.runFill(makeFillData({ tracked: true }));
        fakeChrome().runtime.sendMessage.mockResolvedValue({ ok: false, error: "Sign in again." });
        const root = document.getElementById("jobpilot-panel-host")?.shadowRoot;
        const textarea = root?.querySelector("textarea");
        const apply = Array.from(root?.querySelectorAll("button") ?? []).find((b) => b.textContent === "Fill answers");
        if (!textarea || !apply) throw new Error("panel incomplete");

        textarea.value = "Mission";
        apply.click();

        await vi.waitFor(() =>
            expect(document.getElementById("jobpilot-panel-host")?.shadowRoot?.textContent).toContain(
                "Filled on the page, but not saved: Sign in again.",
            ),
        );
    });

    it("drops a question from the panel once its field has left the page", async () => {
        html(FORM.replace("</form>", '<label for="hobby">Favourite hobby?</label><input id="hobby"></form>'));
        await content.runFill(makeFillData({ tracked: true }));
        const panel = () => document.getElementById("jobpilot-panel-host")?.shadowRoot;
        expect(panel()?.textContent).toContain("Favourite hobby?");

        byId("hobby").remove();
        fakeChrome().runtime.sendMessage.mockResolvedValue({ ok: true, value: null });
        const textarea = panel()?.querySelector("textarea");
        const apply = Array.from(panel()?.querySelectorAll("button") ?? []).find((b) => b.textContent === "Fill answers");
        if (!textarea || !apply) throw new Error("panel incomplete");
        textarea.value = "Mission";
        apply.click();

        await vi.waitFor(() => expect(fakeChrome().runtime.sendMessage).toHaveBeenCalled());
        expect(panel()?.textContent).not.toContain("Favourite hobby?");
    });
});

describe("tab messages", () => {
    it("ping replies null", async () => {
        expect(await deliver({ type: "ping" })).toEqual({ ok: true, value: null });
    });

    it("fill replies with the frame result", async () => {
        html(FORM);
        const reply = (await deliver({ type: "fill", data: makeFillData() })) as { ok: true; value: FrameResult };
        expect(reply.ok).toBe(true);
        expect(reply.value.filled.length).toBe(6);
    });

    it("clear removes highlights and the panel", async () => {
        html(FORM);
        await deliver({ type: "fill", data: makeFillData() });
        await deliver({ type: "clear" });
        expect(document.querySelectorAll(`.${FILLED_CLASS}, .${PENDING_CLASS}`)).toHaveLength(0);
        expect(document.getElementById("jobpilot-panel-host")).toBeNull();
    });

    it("suggest redraws the panel with the stored answer beside its question", async () => {
        html(FORM);
        await deliver({ type: "fill", data: makeFillData() });
        expect(panelText()).not.toContain("From your answer bank");

        await deliver({
            type: "suggest",
            suggestions: [{ selector: "#why", key: "why_here", answer: "The team ships." }],
            error: null,
        });

        expect(panelText()).toContain("From your answer bank: The team ships.");
        expect(byId<HTMLTextAreaElement>("why").value).toBe("");
    });

    it("a new fill drops the last fill's suggestions", async () => {
        html(FORM);
        await deliver({ type: "fill", data: makeFillData() });
        await deliver({
            type: "suggest",
            suggestions: [{ selector: "#why", key: "why_here", answer: "The team ships." }],
            error: null,
        });

        await deliver({ type: "fill", data: makeFillData() });

        expect(panelText()).not.toContain("From your answer bank");
    });

    it("capture replies with the page payload", async () => {
        html(`<main><h1>Engineer</h1><p>${"Responsibilities include building things. ".repeat(12)}</p></main>`);
        const reply = (await deliver({ type: "capture" })) as { ok: true; value: { region: string } };
        expect(reply.value.region).toBe("main");
    });

    it("a thrown error becomes an error reply", async () => {
        html(``);
        expect(await deliver({ type: "capture" })).toEqual({ ok: false, error: "Found no readable content on this page." });
    });
});

describe("the parts of a resume tailoring changes", () => {
    const role = { location: null, start: "2020", end: null, current: false, projects: [] };
    const profile = makeProfile({
        work: [
            { ...role, id: "w1", title: "Lead", company: "Example Corp", current: true, bullets: ["Ran Kubernetes", "Led six"],
              projects: [{ name: "Search", bullets: ["Built an API"] }] },
            { ...role, id: "w2", title: "Engineer", company: "Globex", bullets: ["Wrote services"] },
        ],
        skill: [
            { id: "s1", name: "Cloud", items: ["AWS", "Kubernetes"] },
            { id: "s2", name: "Languages", items: ["Python"] },
        ],
    });
    const block = (n: number, company: string) => `
        <div><label for="c${n}">Company</label><input id="c${n}" value="${company}"></div>
        <div><label for="d${n}">Role Description</label><textarea id="d${n}"></textarea></div>`;
    const CURRENT = "• Ran Kubernetes\n• Led six\nSearch\n• Built an API";

    it("fills skills and the current role's description", async () => {
        html(`<form><label for="s">Skills</label><input id="s">
            <label for="d0">Key responsibilities</label><textarea id="d0"></textarea></form>`);
        const result = await content.runFill(makeFillData({ profile }));
        expect(byId<HTMLInputElement>("s").value).toBe("AWS, Kubernetes, Python");
        expect(byId<HTMLTextAreaElement>("d0").value).toBe(CURRENT);
        expect(result.pending).toEqual([]);
    });

    it("gives each repeated job block its own role, and asks when the company is not one it knows", async () => {
        html(`<form>${block(1, "globex")}${block(2, "")}${block(3, "Initech")}</form>`);
        const result = await content.runFill(makeFillData({ profile }));
        expect(byId<HTMLTextAreaElement>("d1").value).toBe("• Wrote services");
        expect(byId<HTMLTextAreaElement>("d2").value).toBe(CURRENT);
        expect(byId<HTMLTextAreaElement>("d3").value).toBe("");
        expect(result.pending.map((question) => question.selector)).toEqual(["#d3"]);
    });

    it("never answers a yes/no question with resume text", async () => {
        html(`<form><fieldset><legend>Do your current responsibilities include hiring?</legend>
            <label><input type="radio" name="h" value="1"> Yes</label>
            <label><input type="radio" name="h" value="0"> No</label></fieldset></form>`);
        const result = await content.runFill(makeFillData({ profile }));
        expect(result.filled).toEqual([]);
        expect(result.pending).toHaveLength(1);
    });
});
