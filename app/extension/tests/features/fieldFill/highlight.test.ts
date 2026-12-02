import { describe, expect, it } from "vitest";

import {
    clearMarks,
    FILLED_CLASS,
    markFilled,
    markPending,
    PENDING_CLASS,
} from "@/features/fieldFill/highlight";

import { byId, html } from "../../support/dom";

function giveHeight(el: HTMLElement, height: number): void {
    el.getBoundingClientRect = () => new DOMRect(0, 0, 100, height);
}

describe("markFilled (FR-5.4)", () => {
    it("adds the filled class, a title naming the source, and injects the stylesheet once", () => {
        html(`<input id="a"><input id="b">`);
        markFilled(byId("a"), "your profile");
        markFilled(byId("b"), "your answer bank");

        expect(byId("a")).toHaveClass(FILLED_CLASS);
        expect(byId("a")).toHaveAttribute("title", "JobPilot filled this from your profile");
        expect(byId("b")).toHaveAttribute("title", "JobPilot filled this from your answer bank");

        const styles = document.querySelectorAll("#jobpilot-highlight-style");
        expect(styles).toHaveLength(1);
        expect(styles[0]?.textContent).toContain(`.${FILLED_CLASS}`);
        expect(styles[0]?.textContent).toMatch(/outline:/);
    });

    it("marks the visible wrapper when the control itself has no size", () => {
        html(`<div id="drop"><input id="f" type="file"></div>`);
        giveHeight(byId("f"), 0);
        giveHeight(byId("drop"), 40);

        markFilled(byId("f"), "your base resume");
        expect(byId("drop")).toHaveClass(FILLED_CLASS);
    });

    it("marks the control itself when it is visible", () => {
        html(`<div id="wrap"><input id="f"></div>`);
        giveHeight(byId("f"), 20);
        giveHeight(byId("wrap"), 40);

        markFilled(byId("f"), "your profile");
        expect(byId("f")).toHaveClass(FILLED_CLASS);
        expect(byId("wrap")).not.toHaveClass(FILLED_CLASS);
    });
});

describe("markPending", () => {
    it("adds the pending class and an explanatory title", () => {
        html(`<input id="a">`);
        markPending(byId("a"));
        expect(byId("a")).toHaveClass(PENDING_CLASS);
        expect(byId("a").getAttribute("title")).toMatch(/you fill it in/);
    });
});

describe("clearMarks", () => {
    it("removes both marks and their titles", () => {
        html(`<input id="a"><input id="b"><input id="c" title="page's own">`);
        markFilled(byId("a"), "your profile");
        markPending(byId("b"));

        clearMarks(document);
        expect(document.querySelectorAll(`.${FILLED_CLASS}, .${PENDING_CLASS}`)).toHaveLength(0);
        expect(byId("a")).not.toHaveAttribute("title");
        expect(byId("b")).not.toHaveAttribute("title");
        expect(byId("c")).toHaveAttribute("title", "page's own");
    });
});
