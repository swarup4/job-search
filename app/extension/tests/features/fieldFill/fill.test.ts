import { describe, expect, it, vi } from "vitest";

import { attachFile, fillField } from "@/features/fieldFill/fill";
import { scan, type ScannedField } from "@/features/fieldFill/scan";

import { byId, html } from "../../support/dom";

function only(): ScannedField {
    const [field] = scan(document);
    if (!field) throw new Error("fixture has no scannable field");
    return field;
}

function recordEvents(el: EventTarget, ...names: string[]): string[] {
    const seen: string[] = [];
    for (const name of names) el.addEventListener(name, () => seen.push(name));
    return seen;
}

describe("fillField — text", () => {
    it("sets the value and fires bubbling input then change", async () => {
        html(`<form><label for="n">Full name</label><input id="n"></form>`);
        const input = byId<HTMLInputElement>("n");
        const seen = recordEvents(document, "input", "change");

        expect(await fillField(only(), "Test Applicant")).toBe(true);
        expect(input.value).toBe("Test Applicant");
        expect(seen).toEqual(["input", "change"]);
    });

    it("goes through the prototype setter, so an instance-level override (React) cannot swallow it", async () => {
        html(`<label for="n">Full name</label><input id="n">`);
        const input = byId<HTMLInputElement>("n");
        const shadowed = vi.fn();
        Object.defineProperty(input, "value", {
            configurable: true,
            get: () => "",
            set: shadowed,
        });
        const field = only();
        await fillField(field, "Test Applicant");

        expect(shadowed).not.toHaveBeenCalled();
        const native = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.get;
        expect(native?.call(input)).toBe("Test Applicant");
    });

    it("fills a textarea and a date input", async () => {
        html(`<label for="t">Cover letter</label><textarea id="t"></textarea>`);
        expect(await fillField(only(), "Hello")).toBe(true);
        expect(byId<HTMLTextAreaElement>("t").value).toBe("Hello");

        html(`<label for="d">Start date</label><input id="d" type="date">`);
        expect(await fillField(only(), "2026-03-01")).toBe(true);
        expect(byId<HTMLInputElement>("d").value).toBe("2026-03-01");
    });
});

describe("fillField — select", () => {
    const SELECT = `
        <label for="s">Work authorization</label>
        <select id="s">
            <option value="">Select one</option>
            <option value="y">Yes</option>
            <option value="n">No</option>
        </select>`;

    it("picks the matching option by text and fires input/change", async () => {
        html(SELECT);
        const select = byId<HTMLSelectElement>("s");
        const seen = recordEvents(select, "input", "change");

        expect(await fillField(only(), "No")).toBe(true);
        expect(select.value).toBe("n");
        expect(seen).toEqual(["input", "change"]);
    });

    it("treats true/false as yes/no", async () => {
        html(SELECT);
        expect(await fillField(only(), "true")).toBe(true);
        expect(byId<HTMLSelectElement>("s").value).toBe("y");
    });

    it("matches by prefix", async () => {
        html(`
            <label for="s">Country</label>
            <select id="s"><option value="1">Testland (TL)</option><option value="2">Exampleland</option></select>`);
        expect(await fillField(only(), "Testland")).toBe(true);
        expect(byId<HTMLSelectElement>("s").value).toBe("1");
    });

    it("returns false when no option matches", async () => {
        html(`
            <label for="s">Country</label>
            <select id="s"><option value="1">Testland</option><option value="2">Exampleland</option></select>`);
        expect(await fillField(only(), "Nowhere")).toBe(false);
        expect(byId<HTMLSelectElement>("s").value).toBe("1");
    });

    it("leaves a select with a blank placeholder pending when no option matches", async () => {
        html(`
            <label for="s">Country</label>
            <select id="s">
                <option value=""></option>
                <option value="1">Testland</option>
                <option value="2">Exampleland</option>
            </select>`);
        expect(await fillField(only(), "Nowhere")).toBe(false);
    });
});

describe("fillField — radio", () => {
    it("clicks the option whose label matches and the page sees the click", async () => {
        html(`
            <fieldset><legend>Willing to relocate?</legend>
                <label><input type="radio" name="r" id="ry" value="1"> Yes</label>
                <label><input type="radio" name="r" id="rn" value="0"> No</label>
            </fieldset>`);
        const no = byId<HTMLInputElement>("rn");
        const seen = recordEvents(no, "click", "change");

        expect(await fillField(only(), "No")).toBe(true);
        expect(no.checked).toBe(true);
        expect(byId<HTMLInputElement>("ry").checked).toBe(false);
        expect(seen).toContain("click");
        expect(seen).toContain("change");
    });

    it("returns false when no option matches", async () => {
        html(`
            <fieldset><legend>Gender</legend>
                <label><input type="radio" name="g" value="a"> Woman</label>
                <label><input type="radio" name="g" value="b"> Man</label>
            </fieldset>`);
        expect(await fillField(only(), "Prefer to self-describe")).toBe(false);
        expect(document.querySelectorAll("input:checked")).toHaveLength(0);
    });
});

describe("fillField — checkbox", () => {
    it("checks on a yes and leaves it on a second yes", async () => {
        html(`<label><input type="checkbox" id="c"> I agree to the terms</label>`);
        const box = byId<HTMLInputElement>("c");
        expect(await fillField(only(), "Yes")).toBe(true);
        expect(box.checked).toBe(true);
        expect(await fillField(only(), "agree")).toBe(true);
        expect(box.checked).toBe(true);
    });

    it("unchecks on a no", async () => {
        html(`<label><input type="checkbox" id="c" checked> Subscribe</label>`);
        expect(await fillField(only(), "No")).toBe(true);
        expect(byId<HTMLInputElement>("c").checked).toBe(false);
    });

    it("refuses a value that is not a yes/no", async () => {
        html(`<label><input type="checkbox" id="c"> Subscribe</label>`);
        expect(await fillField(only(), "Maybe later")).toBe(false);
        expect(byId<HTMLInputElement>("c").checked).toBe(false);
    });
});

describe("fillField — combobox", () => {
    it("opens it, types, and clicks the matching option", async () => {
        html(`
            <label for="cb">School</label>
            <input id="cb" role="combobox" aria-controls="list">
            <ul id="list" role="listbox">
                <li role="option" id="o1">Sample College</li>
                <li role="option" id="o2">Example University</li>
            </ul>`);
        const clicked = vi.fn();
        byId("o2").addEventListener("click", clicked);

        expect(await fillField(only(), "Example University")).toBe(true);
        expect(clicked).toHaveBeenCalledTimes(1);
        expect(byId<HTMLInputElement>("cb").value).toBe("Example University");
    });

    it("gives up when no listbox appears", async () => {
        vi.useFakeTimers();
        try {
            html(`<label for="cb">School</label><input id="cb" role="combobox">`);
            const pending = fillField(only(), "Example University");
            await vi.advanceTimersByTimeAsync(1500);
            expect(await pending).toBe(false);
        } finally {
            vi.useRealTimers();
        }
    });
});

describe("fillField — file", () => {
    it("never fills a file input through fillField", async () => {
        html(`<label for="f">Resume</label><input id="f" type="file">`);
        expect(await fillField(only(), "resume.pdf")).toBe(false);
        expect(byId<HTMLInputElement>("f").files).toHaveLength(0);
    });
});

describe("attachFile", () => {
    it("returns false and leaves the input empty where DataTransfer is unavailable", () => {
        html(`<input id="f" type="file">`);
        const input = byId<HTMLInputElement>("f");
        expect(attachFile(input, "resume.pdf", btoa("%PDF"))).toBe(false);
        expect(input.files).toHaveLength(0);
    });
});
