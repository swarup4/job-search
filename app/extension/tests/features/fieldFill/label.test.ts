import { describe, expect, it } from "vitest";

import { humanize, labelFor, labelForRadioGroup, normalize } from "@/features/fieldFill/label";

import { byId, html } from "../../support/dom";

describe("normalize", () => {
    it("lowercases, strips required markers and punctuation, collapses spaces", () => {
        expect(normalize("  First   Name *")).toBe("first name");
        expect(normalize("Email (required)")).toBe("email");
        expect(normalize("Phone (optional)")).toBe("phone");
        expect(normalize("What’s your notice period?")).toBe("what's your notice period");
    });
});

describe("humanize", () => {
    it("splits camelCase, snake_case and bracketed names", () => {
        expect(humanize("firstName")).toBe("first Name");
        expect(humanize("first_name")).toBe("first name");
        expect(humanize("urls[LinkedIn]")).toBe("urls Linked In");
    });
});

describe("labelFor resolution order", () => {
    it("prefers label text over aria-label, placeholder and name", () => {
        html(`
            <label for="f">Given name</label>
            <input id="f" name="fname" aria-label="Aria name" placeholder="Placeholder name">
        `);
        expect(labelFor(byId("f"))).toBe("Given name");
    });

    it("reads a wrapping label without the control's own text", () => {
        html(`<label>Surname <select id="f"><option>Option text</option></select></label>`);
        expect(labelFor(byId("f"))).toBe("Surname");
    });

    it("prefers aria-labelledby above everything", () => {
        html(`
            <span id="a">Preferred</span><span id="b">name</span>
            <label for="f">Label text</label>
            <input id="f" aria-labelledby="a b">
        `);
        expect(labelFor(byId("f"))).toBe("Preferred name");
    });

    it("falls back to aria-label when there is no label", () => {
        html(`<div><input id="f" name="fname" aria-label="Aria name" placeholder="Placeholder"></div><input>`);
        expect(labelFor(byId("f"))).toBe("Aria name");
    });

    it("falls back to placeholder when there is no label or aria-label", () => {
        html(`<div><input id="f" name="fname" placeholder="Placeholder name"></div><input>`);
        expect(labelFor(byId("f"))).toBe("Placeholder name");
    });

    it("falls back to a humanized name, then id", () => {
        html(`<div><input id="x1" name="phoneNumber"></div><input>`);
        expect(labelFor(byId("x1"))).toBe("phone Number");

        html(`<div><input id="postal_code"></div><input>`);
        expect(labelFor(byId("postal_code"))).toBe("postal code");
    });

    it("uses Workday's data-automation-id before the name", () => {
        html(`<div><input id="i1" data-automation-id="legalNameSection_firstName" name="x"></div><input>`);
        expect(labelFor(byId("i1"))).toBe("legal Name Section first Name");
    });

    it("finds a sibling label in a wrapper that holds only this control", () => {
        html(`<div class="field"><div class="field-label">City</div><input id="f"></div>`);
        expect(labelFor(byId("f"))).toBe("City");
    });

    it("does not borrow a label from a wrapper holding several controls", () => {
        html(`
            <div>
                <span class="label">First field</span>
                <input id="one">
                <input id="two" name="second_thing">
            </div>
        `);
        expect(labelFor(byId("two"))).toBe("second thing");
    });

    it("returns an empty string for a control with nothing to go on", () => {
        html(`<div><input id=""></div>`);
        const input = document.querySelector("input");
        if (!input) throw new Error("fixture");
        expect(labelFor(input)).toBe("");
    });
});

describe("labelForRadioGroup", () => {
    it("reads the fieldset legend, not an option label", () => {
        html(`
            <fieldset>
                <legend>Will you require sponsorship?</legend>
                <label><input type="radio" name="s" value="y"> Yes</label>
                <label><input type="radio" name="s" value="n"> No</label>
            </fieldset>
        `);
        const group = Array.from(document.querySelectorAll<HTMLInputElement>("input[name='s']"));
        expect(labelForRadioGroup(group)).toBe("Will you require sponsorship?");
    });

    it("reads aria-labelledby on a radiogroup", () => {
        html(`
            <p id="q">Willing to relocate?</p>
            <div role="radiogroup" aria-labelledby="q">
                <label><input type="radio" name="r"> Yes</label>
                <label><input type="radio" name="r"> No</label>
            </div>
        `);
        const group = Array.from(document.querySelectorAll<HTMLInputElement>("input[name='r']"));
        expect(labelForRadioGroup(group)).toBe("Willing to relocate?");
    });

    it("climbs to the wrapper containing the whole group when there is no fieldset", () => {
        html(`
            <div>
                <div class="question-label">Gender</div>
                <div><label><input type="radio" name="g"> Woman</label></div>
                <div><label><input type="radio" name="g"> Man</label></div>
            </div>
        `);
        const group = Array.from(document.querySelectorAll<HTMLInputElement>("input[name='g']"));
        expect(labelForRadioGroup(group)).toBe("Gender");
    });

    it("returns empty for an empty group", () => {
        expect(labelForRadioGroup([])).toBe("");
    });
});
