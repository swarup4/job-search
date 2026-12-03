import { describe, expect, it } from "vitest";

import { detect } from "@/features/ats";
import { greenhouse } from "@/features/ats/greenhouse";
import { lever } from "@/features/ats/lever";
import { linkedin } from "@/features/ats/linkedin";
import { firstFileInput } from "@/features/ats/types";
import { workday } from "@/features/ats/workday";
import { scan } from "@/features/fieldFill/scan";

import { docAt } from "../../support/dom";

const LEVER_PAGE = `
<form action="/examplecorp/1234/apply" method="post">
    <div class="application-question">
        <div class="application-label">Full name</div>
        <div class="application-field"><input type="text" name="name"></div>
    </div>
    <div class="application-question">
        <div class="application-label">Email</div>
        <div class="application-field"><input type="email" name="email"></div>
    </div>
    <div class="application-question">
        <div class="application-label">LinkedIn URL</div>
        <div class="application-field"><input type="text" name="urls[LinkedIn]"></div>
    </div>
    <input type="file" name="resume">
    <button type="submit">Submit application</button>
</form>`;

const GREENHOUSE_PAGE = `
<form id="search"><label for="q">Search</label><input id="q"></form>
<div id="application_form">
    <label for="first_name">First Name</label><input id="first_name" name="job_application[first_name]">
    <label for="last_name">Last Name</label><input id="last_name" name="job_application[last_name]">
    <label for="email">Email</label><input id="email" name="job_application[email]">
    <input id="cover_letter" type="file" name="cover_letter">
    <input id="resume" type="file" name="resume">
</div>`;

const WORKDAY_PAGE = `
<div data-automation-id="applyFlowPage">
    <div><input data-automation-id="legalNameSection_firstName"></div>
    <div><input data-automation-id="legalNameSection_lastName"></div>
    <div><input data-automation-id="email"></div>
    <input type="file" data-automation-id="file-upload-input-ref">
</div>`;

const LINKEDIN_MODAL = `
<div class="jobs-easy-apply-modal">
    <label for="phone">Mobile phone number</label><input id="phone">
</div>`;

describe("lever", () => {
    it("matches lever.co hosts only", () => {
        expect(lever.matches(new URL("https://jobs.lever.co/examplecorp/1234/apply"), docAt("https://jobs.lever.co/"))).toBe(true);
        expect(lever.matches(new URL("https://jobs.eu.lever.co/examplecorp/1"), docAt("https://jobs.eu.lever.co/"))).toBe(true);
        expect(lever.matches(new URL("https://notlever.co.example/"), docAt("https://notlever.co.example/"))).toBe(false);
        expect(lever.matches(new URL("https://example.com/lever.co"), docAt("https://example.com/"))).toBe(false);
    });

    it("roots at the apply form and extracts its fields", () => {
        const doc = docAt("https://jobs.lever.co/examplecorp/1234/apply", LEVER_PAGE);
        const root = lever.root?.(doc);
        if (!root) throw new Error("no root");
        const labels = scan(root).filter((field) => field.kind !== "file").map((field) => field.label);
        expect(labels).toEqual(["Full name", "Email", "LinkedIn URL"]);
        expect(lever.resumeInput?.(doc)?.name).toBe("resume");
    });
});

describe("greenhouse", () => {
    it("matches greenhouse.io hosts, or an embedded board by its DOM", () => {
        expect(greenhouse.matches(new URL("https://boards.greenhouse.io/examplecorp/jobs/1"), docAt("https://boards.greenhouse.io/"))).toBe(true);
        expect(greenhouse.matches(new URL("https://job-boards.greenhouse.io/x"), docAt("https://job-boards.greenhouse.io/"))).toBe(true);

        const embedded = docAt("https://careers.example.com/jobs/1", `<div id="grnhse_app"></div>`);
        expect(greenhouse.matches(new URL(embedded.location.href), embedded)).toBe(true);

        const plain = docAt("https://careers.example.com/jobs/1", `<form id="contact"></form>`);
        expect(greenhouse.matches(new URL(plain.location.href), plain)).toBe(false);
    });

    it("roots at the application form, ignoring the search form, and finds the resume input", () => {
        const doc = docAt("https://boards.greenhouse.io/examplecorp/jobs/1", GREENHOUSE_PAGE);
        const root = greenhouse.root?.(doc);
        if (!root) throw new Error("no root");
        const labels = scan(root).filter((field) => field.kind !== "file").map((field) => field.label);
        expect(labels).toEqual(["First Name", "Last Name", "Email"]);
        expect(greenhouse.resumeInput?.(doc)?.id).toBe("resume");
    });

    it("falls back to <main> when no known form container is present", () => {
        const doc = docAt("https://boards.greenhouse.io/x", `<main id="m"><input></main>`);
        expect((greenhouse.root?.(doc) as Element | null)?.id).toBe("m");
    });
});

describe("workday", () => {
    it("matches myworkdayjobs.com and myworkdaysite.com", () => {
        expect(workday.matches(new URL("https://examplecorp.wd1.myworkdayjobs.com/en-US/careers/job/1"), docAt("https://a.myworkdayjobs.com/"))).toBe(true);
        expect(workday.matches(new URL("https://wd3.myworkdaysite.com/recruiting/x"), docAt("https://a.myworkdaysite.com/"))).toBe(true);
        expect(workday.matches(new URL("https://workday.example.com/"), docAt("https://workday.example.com/"))).toBe(false);
    });

    it("extracts fields named by data-automation-id inside the apply flow", () => {
        const doc = docAt("https://examplecorp.wd1.myworkdayjobs.com/apply", WORKDAY_PAGE);
        const root = workday.root?.(doc);
        if (!root) throw new Error("no root");
        const keys = scan(root).filter((field) => field.kind !== "file").map((field) => field.key);
        expect(keys).toEqual([
            "legal name section first name",
            "legal name section last name",
            "email",
        ]);
        expect(workday.resumeInput?.(doc)?.getAttribute("data-automation-id")).toBe("file-upload-input-ref");
    });

    it("reports the sign-in wall as blocked", () => {
        const wall = docAt("https://x.myworkdayjobs.com/", `<input data-automation-id="password" type="password">`);
        expect(workday.blocked?.(wall)).toMatch(/Sign in to Workday/);
        expect(workday.blocked?.(docAt("https://x.myworkdayjobs.com/", WORKDAY_PAGE))).toBeNull();
    });
});

describe("linkedin", () => {
    it("matches linkedin.com", () => {
        expect(linkedin.matches(new URL("https://www.linkedin.com/jobs/view/1"), docAt("https://www.linkedin.com/"))).toBe(true);
        expect(linkedin.matches(new URL("https://example.com/linkedin.com"), docAt("https://example.com/"))).toBe(false);
    });

    it("is blocked until the Easy Apply modal is open, then roots in it", () => {
        const closed = docAt("https://www.linkedin.com/jobs/view/1", `<button>Easy Apply</button>`);
        expect(linkedin.blocked?.(closed)).toMatch(/Easy Apply/);
        expect(linkedin.root?.(closed)).toBeNull();

        const open = docAt("https://www.linkedin.com/jobs/view/1", LINKEDIN_MODAL);
        expect(linkedin.blocked?.(open)).toBeNull();
        const root = linkedin.root?.(open);
        if (!root) throw new Error("no root");
        expect(scan(root).map((field) => field.label)).toEqual(["Mobile phone number"]);
    });

    it("has no resume input — LinkedIn offers its own stored files", () => {
        expect(linkedin.resumeInput).toBeUndefined();
    });
});

describe("firstFileInput", () => {
    it("prefers an input named like a resume over the first file input", () => {
        const doc = docAt("https://example.com/", `
            <input type="file" id="photo">
            <input type="file" id="cv_upload">`);
        expect(firstFileInput(doc)?.id).toBe("cv_upload");
    });

    it("falls back to the first file input, and null when there is none", () => {
        expect(firstFileInput(docAt("https://example.com/", `<input type="file" id="a"><input type="file" id="b">`))?.id).toBe("a");
        expect(firstFileInput(docAt("https://example.com/", `<input>`))).toBeNull();
    });
});

describe("detect", () => {
    it.each([
        ["https://jobs.lever.co/examplecorp/1/apply", "", "lever"],
        ["https://boards.greenhouse.io/examplecorp/jobs/1", "", "greenhouse"],
        ["https://careers.example.com/jobs/1", `<div id="grnhse_app"></div>`, "greenhouse"],
        ["https://examplecorp.wd1.myworkdayjobs.com/job/1", "", "workday"],
        ["https://www.linkedin.com/jobs/view/1", "", "linkedin_easy_apply"],
        ["https://careers.example.com/jobs/1", "<form></form>", "other"],
    ])("%s → %s", (url, markup, platform) => {
        expect(detect(docAt(url, markup)).platform).toBe(platform);
    });

    it("the generic adapter roots at the first form, or body", () => {
        const withForm = docAt("https://careers.example.com/", `<form id="f"></form>`);
        expect((detect(withForm).root?.(withForm) as Element | null)?.id).toBe("f");

        const bare = docAt("https://careers.example.com/", `<input>`);
        expect(detect(bare).root?.(bare)).toBe(bare.body);
    });
});
