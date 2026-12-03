import { describe, expect, it } from "vitest";

import { scan, type ScannedField } from "@/features/fieldFill/scan";

import { byId, html } from "../../support/dom";

function byLabel(fields: ScannedField[], label: string): ScannedField {
    const field = fields.find((candidate) => candidate.label === label);
    if (!field) throw new Error(`no field labelled ${label}: ${fields.map((f) => f.label).join(", ")}`);
    return field;
}

const APPLICATION_FORM = `
<form id="application">
    <label for="first_name">First Name *</label>
    <input id="first_name" name="first_name" required>

    <label for="email">Email</label>
    <input id="email" type="email" name="email" value="prefilled@example.com">

    <label for="cover">Cover Letter</label>
    <textarea id="cover" name="cover_letter"></textarea>

    <label for="country">Country</label>
    <select id="country" name="country" aria-required="true">
        <option value="">Select...</option>
        <option value="tl">Testland</option>
        <option value="el">Exampleland</option>
    </select>

    <fieldset>
        <legend>Are you willing to relocate?</legend>
        <label><input type="radio" name="relocate" value="yes"> Yes</label>
        <label><input type="radio" name="relocate" value="no"> No</label>
    </fieldset>

    <label><input type="checkbox" id="terms" name="terms"> I agree to the terms</label>

    <label for="start">Start date</label>
    <input id="start" type="date" name="start">

    <label for="resume">Resume</label>
    <input id="resume" type="file" name="resume" style="display:none">

    <label for="school">School</label>
    <input id="school" role="combobox" aria-controls="school-list">
    <ul id="school-list" role="listbox">
        <li role="option">Example University</li>
        <li role="option">Sample College</li>
    </ul>

    <input type="hidden" name="token" value="x">
    <input type="password" name="pw" aria-label="Password">
    <input name="csrf_token" aria-label="CSRF">
    <input name="_hp" aria-label="Leave empty">
    <label for="ro">Read only</label><input id="ro" readonly>
    <label for="dis">Disabled</label><input id="dis" disabled>
    <label for="hidden">Hidden step</label><input id="hidden" style="display:none">
    <div aria-hidden="true"><label for="ah">Aria hidden</label><input id="ah"></div>
    <button type="submit">Submit application</button>
    <input type="submit" value="Send">
</form>`;

describe("scan", () => {
    it("finds every answerable control in a realistic application form", () => {
        html(APPLICATION_FORM);
        const fields = scan(document);

        expect(fields.map((field) => [field.label, field.kind])).toEqual([
            ["First Name *", "text"],
            ["Email", "text"],
            ["Cover Letter", "textarea"],
            ["Country", "select"],
            ["Are you willing to relocate?", "radio"],
            ["I agree to the terms", "checkbox"],
            ["Start date", "date"],
            ["Resume", "file"],
            ["School", "combobox"],
        ]);
    });

    it("never offers a submit control, password, hidden, honeypot, disabled or invisible field", () => {
        html(APPLICATION_FORM);
        const labels = scan(document).map((field) => field.label);
        for (const excluded of ["Password", "CSRF", "Leave empty", "Read only", "Disabled", "Hidden step", "Aria hidden"]) {
            expect(labels).not.toContain(excluded);
        }
        expect(scan(document).some((field) => field.el.matches("[type='submit'], button"))).toBe(false);
    });

    it("normalizes the key, records required, prefilled and options", () => {
        html(APPLICATION_FORM);
        const fields = scan(document);

        const first = byLabel(fields, "First Name *");
        expect(first.key).toBe("first name");
        expect(first.required).toBe(true);
        expect(first.prefilled).toBe(false);
        expect(first.selector).toBe("#first_name");

        expect(byLabel(fields, "Email").prefilled).toBe(true);
        expect(byLabel(fields, "Country").required).toBe(true);
        expect(byLabel(fields, "Country").options).toEqual(["Select...", "Testland", "Exampleland"]);
        expect(byLabel(fields, "School").options).toEqual(["Example University", "Sample College"]);

        const radio = byLabel(fields, "Are you willing to relocate?");
        expect(radio.group).toHaveLength(2);
        expect(radio.options).toEqual(["Yes", "No"]);
    });

    it("scans a radio group once and marks it prefilled when one is checked", () => {
        html(`
            <fieldset><legend>Veteran status</legend>
                <label><input type="radio" name="v" value="a" checked> Not a veteran</label>
                <label><input type="radio" name="v" value="b"> Veteran</label>
            </fieldset>`);
        const fields = scan(document);
        expect(fields).toHaveLength(1);
        expect(fields[0]?.prefilled).toBe(true);
    });

    it("treats a select resting on its placeholder as not prefilled", () => {
        html(`
            <label for="s">Gender</label>
            <select id="s"><option value="">Choose</option><option value="w">Woman</option></select>`);
        expect(scan(document)[0]?.prefilled).toBe(false);
        byId<HTMLSelectElement>("s").selectedIndex = 1;
        expect(scan(document)[0]?.prefilled).toBe(true);
    });

    it("skips a <button> without type=button, which would submit when clicked to open", () => {
        html(`
            <form>
                <label for="b1">Country</label><button id="b1" aria-haspopup="listbox">Pick</button>
                <label for="b2">State</label><button id="b2" type="button" aria-haspopup="listbox">Pick</button>
            </form>`);
        const fields = scan(document);
        expect(fields.map((field) => field.el.id)).toEqual(["b2"]);
        expect(fields[0]?.kind).toBe("combobox");
    });

    it("limits the scan to the root it is given", () => {
        html(`
            <form id="search"><label for="q">Search jobs</label><input id="q"></form>
            <form id="apply"><label for="n">Full name</label><input id="n"></form>`);
        expect(scan(byId("apply")).map((field) => field.label)).toEqual(["Full name"]);
    });

    it("skips a radio without a name", () => {
        html(`<label><input type="radio"> Lonely</label>`);
        expect(scan(document)).toEqual([]);
    });
});
