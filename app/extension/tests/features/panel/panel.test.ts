import { describe, expect, it, vi } from "vitest";

import { closePanel, renderPanel, type PanelHandlers } from "@/features/panel";
import type { FrameResult } from "@/shared/messages";

function result(overrides: Partial<FrameResult> = {}): FrameResult {
    return {
        platform: "greenhouse",
        scanned: 3,
        filled: [
            { selector: "#email", label: "Email", value: "applicant@example.com", source: "profile", highlighted: true },
        ],
        pending: [
            { selector: "#why", question: "Why this team?", kind: "textarea", options: [] },
            { selector: "#visa", question: "Visa status", kind: "select", options: ["Citizen", "Visa holder"] },
        ],
        answered: [],
        resumeAttached: false,
        resumeHint: null,
        blocked: null,
        ...overrides,
    };
}

function handlers(overrides: Partial<PanelHandlers> = {}): PanelHandlers {
    return {
        onAnswer: vi.fn(async () => undefined),
        onClearHighlights: vi.fn(),
        onSubmitted: null,
        ...overrides,
    };
}

function shadow(): ShadowRoot {
    const root = document.getElementById("jobpilot-panel-host")?.shadowRoot;
    if (!root) throw new Error("panel not rendered");
    return root;
}

function button(root: ShadowRoot, text: string): HTMLButtonElement {
    const found = Array.from(root.querySelectorAll("button")).find((b) => b.textContent === text);
    if (!found) throw new Error(`no button "${text}"`);
    return found;
}

describe("answer bank suggestions (P15-01)", () => {
    it("Use copies the stored answer into the panel's box, never into the form", () => {
        document.body.innerHTML = `<textarea id="why"></textarea>`;
        renderPanel(
            result(),
            handlers({ suggestions: [{ selector: "#why", key: "why_team", answer: "I like the product." }] }),
        );
        const root = shadow();
        expect(root.textContent).toContain("From your answer bank: I like the product.");

        button(root, "Use").click();

        expect(root.querySelector<HTMLTextAreaElement>("textarea")?.value).toBe("I like the product.");
        expect((document.getElementById("why") as HTMLTextAreaElement).value).toBe("");
    });

    it("a select is offered only an answer that is one of its options", () => {
        renderPanel(
            result(),
            handlers({ suggestions: [{ selector: "#visa", key: "visa", answer: "Permanent resident" }] }),
        );
        expect(shadow().textContent).not.toContain("From your answer bank");

        renderPanel(result(), handlers({ suggestions: [{ selector: "#visa", key: "visa", answer: "Citizen" }] }));
        button(shadow(), "Use").click();
        expect(shadow().querySelector("select")?.value).toBe("Citizen");
    });

    it("says why there are no suggestions when they could not be fetched", () => {
        renderPanel(result(), handlers({ suggestionError: "Cannot reach the AI tier" }));
        expect(shadow().textContent).toContain("Answer bank suggestions are unavailable: Cannot reach the AI tier");
    });
});

describe("renderPanel", () => {
    it("renders into a shadow root on documentElement and docks the page", () => {
        renderPanel(result(), handlers());
        expect(document.getElementById("jobpilot-panel-host")?.parentElement).toBe(document.documentElement);
        expect(document.documentElement.style.getPropertyValue("width")).toMatch(/calc\(100% - \d+px\)/);

        const root = shadow();
        expect(root.textContent).toContain("1 filled");
        expect(root.textContent).toContain("2 need you");
        expect(root.textContent).toContain("no resume");
        expect(root.textContent).toContain("never submits");
        expect(root.textContent).toContain("applicant@example.com");
    });

    it("keeps its inputs out of the page's querySelectorAll, so scan() never fills them", () => {
        renderPanel(result(), handlers());
        expect(document.querySelectorAll("textarea, select")).toHaveLength(0);
    });

    it("sends only non-blank answers when the user clicks Fill answers", async () => {
        const onAnswer = vi.fn(async () => undefined);
        renderPanel(result(), handlers({ onAnswer }));
        const root = shadow();

        const textarea = root.querySelector("textarea");
        if (!textarea) throw new Error("no textarea");
        textarea.value = "  Because of the problems  ";
        button(root, "Fill answers").click();

        expect(onAnswer).toHaveBeenCalledWith([
            { selector: "#why", question: "Why this team?", value: "Because of the problems" },
        ]);
    });

    it("does nothing when every answer is blank", () => {
        const onAnswer = vi.fn(async () => undefined);
        renderPanel(result(), handlers({ onAnswer }));
        button(shadow(), "Fill answers").click();
        expect(onAnswer).not.toHaveBeenCalled();
    });

    it("renders a select with a blank first option for a select question", () => {
        renderPanel(result(), handlers());
        const options = Array.from(shadow().querySelectorAll("select option")).map((o) => o.textContent);
        expect(options).toEqual(["Leave blank", "Citizen", "Visa holder"]);
    });

    it("offers 'I submitted this' only when tracked, and it calls the handler", async () => {
        renderPanel(result(), handlers());
        expect(shadow().textContent).not.toContain("I submitted this");

        const onSubmitted = vi.fn(async () => undefined);
        renderPanel(result(), handlers({ onSubmitted }));
        const confirm = button(shadow(), "I submitted this");
        confirm.click();
        expect(onSubmitted).toHaveBeenCalledTimes(1);
        await vi.waitFor(() => expect(confirm.textContent).toBe("Marked as applied"));
    });

    it("Clear highlights calls the handler and closes the panel", () => {
        const onClearHighlights = vi.fn();
        renderPanel(result(), handlers({ onClearHighlights }));
        button(shadow(), "Clear highlights").click();
        expect(onClearHighlights).toHaveBeenCalledTimes(1);
        expect(document.getElementById("jobpilot-panel-host")).toBeNull();
        expect(document.documentElement.style.getPropertyValue("width")).toBe("");
    });

    it("re-rendering replaces the panel rather than stacking a second", () => {
        renderPanel(result(), handlers());
        renderPanel(result({ pending: [] }), handlers());
        expect(shadow().querySelectorAll(".panel")).toHaveLength(1);
        expect(document.querySelectorAll("#jobpilot-panel-host")).toHaveLength(1);
    });

    it("shows the resume hint and the attached state", () => {
        renderPanel(result({ resumeAttached: true, resumeHint: "Attach resume.pdf yourself." }), handlers());
        expect(shadow().textContent).toContain("resume attached");
        expect(shadow().textContent).toContain("Attach resume.pdf yourself.");
    });

    it("closePanel removes it", () => {
        renderPanel(result(), handlers());
        closePanel();
        expect(document.getElementById("jobpilot-panel-host")).toBeNull();
    });
});
