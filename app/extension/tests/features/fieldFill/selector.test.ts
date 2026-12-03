import { describe, expect, it } from "vitest";

import { findBySelector, selectorFor } from "@/features/fieldFill/selector";

import { byId, html } from "../../support/dom";

describe("selectorFor", () => {
    it("uses the id when there is one, escaped", () => {
        html(`<input id="first:name">`);
        const el = byId("first:name");
        const selector = selectorFor(el);
        expect(selector).toBe("#first\\:name");
        expect(findBySelector(selector)).toBe(el);
    });

    it("uses data-automation-id when there is no id", () => {
        html(`<input data-automation-id="email">`);
        const el = document.querySelector("input");
        if (!el) throw new Error("fixture");
        expect(selectorFor(el)).toBe('[data-automation-id="email"]');
    });

    it("uses tag, name and type when there is no id", () => {
        html(`<input type="radio" name="q1" value="a"><input type="radio" name="q1" value="b">`);
        const el = document.querySelector("input");
        if (!el) throw new Error("fixture");
        expect(selectorFor(el)).toBe('input[name="q1"][type="radio"]');
    });

    it("falls back to an nth-of-type path that finds the same element again", () => {
        html(`<form><div><input><input></div></form>`);
        const second = document.querySelectorAll("input")[1];
        if (!second) throw new Error("fixture");
        const selector = selectorFor(second);
        expect(selector).toBe("form > div > input:nth-of-type(2)");
        expect(findBySelector(selector)).toBe(second);
    });
});

describe("findBySelector", () => {
    it("returns null for an invalid selector instead of throwing", () => {
        expect(findBySelector("##not valid")).toBeNull();
    });

    it("returns null when nothing matches", () => {
        html(`<input id="a">`);
        expect(findBySelector("#b")).toBeNull();
    });
});
