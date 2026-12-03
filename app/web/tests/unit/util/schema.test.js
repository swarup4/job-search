import { describe, expect, it } from "vitest";

import {
    MIN_PASSWORD,
    certificationInitialValues,
    certificationSchema,
    educationInitialValues,
    educationSchema,
    experienceInitialValues,
    experienceSchema,
    loginInitialValues,
    loginSchema,
    profileIdentitySchema,
    signupInitialValues,
    signupSchema,
    skillGroupInitialValues,
    skillGroupSchema,
} from "@/util/schema";

/** path -> first message, as Formik shows it, or {} when valid. */
function errorsOf(schema, values) {
    try {
        schema.validateSync(values, { abortEarly: false });
        return {};
    } catch (error) {
        const out = {};
        for (const e of error.inner) out[e.path] ??= e.message;
        return out;
    }
}

describe("loginSchema", () => {
    it("starts empty", () => {
        expect(loginInitialValues).toEqual({ email: "", password: "" });
    });

    it("requires both fields", () => {
        expect(errorsOf(loginSchema, loginInitialValues)).toEqual({
            email: "Enter your email address.",
            password: "Enter your password.",
        });
    });

    it("rejects a malformed email", () => {
        expect(errorsOf(loginSchema, { email: "not-an-email", password: "x" })).toEqual({
            email: "That does not look like an email address.",
        });
    });

    it("trims the email before checking it", () => {
        expect(errorsOf(loginSchema, { email: "  user@example.com  ", password: "x" })).toEqual({});
        expect(errorsOf(loginSchema, { email: "   ", password: "x" })).toEqual({
            email: "Enter your email address.",
        });
    });

    it("does not apply a length rule to the login password", () => {
        expect(errorsOf(loginSchema, { email: "user@example.com", password: "a" })).toEqual({});
    });
});

describe("signupSchema", () => {
    const valid = { name: "Test User", email: "user@example.com", password: "longenough", confirm: "longenough" };

    it("starts empty", () => {
        expect(signupInitialValues).toEqual({ name: "", email: "", password: "", confirm: "" });
    });

    it("accepts a complete form", () => {
        expect(errorsOf(signupSchema, valid)).toEqual({});
    });

    it("requires every field", () => {
        expect(errorsOf(signupSchema, signupInitialValues)).toEqual({
            name: "Enter your name.",
            email: "Enter your email address.",
            password: "Enter a password.",
            confirm: "Type your password again.",
        });
    });

    it("treats a whitespace-only name as missing", () => {
        expect(errorsOf(signupSchema, { ...valid, name: "   " })).toEqual({ name: "Enter your name." });
    });

    it(`requires at least ${MIN_PASSWORD} password characters`, () => {
        const short = "a".repeat(MIN_PASSWORD - 1);
        expect(errorsOf(signupSchema, { ...valid, password: short, confirm: short })).toEqual({
            password: `Use at least ${MIN_PASSWORD} characters for your password.`,
        });
        const exact = "a".repeat(MIN_PASSWORD);
        expect(errorsOf(signupSchema, { ...valid, password: exact, confirm: exact })).toEqual({});
    });

    it("requires the two passwords to match", () => {
        expect(errorsOf(signupSchema, { ...valid, confirm: "different1" })).toEqual({
            confirm: "The two passwords do not match.",
        });
    });
});

describe("profileIdentitySchema", () => {
    const valid = {
        name: "Test User",
        email: "user@example.com",
        role: "Engineer",
        headline: "",
        phone: "+1 (555) 010-0000",
        location: "Springfield",
        summary: "",
        links: [{ label: "GitHub", value: "https://example.com" }],
    };

    it("accepts a complete identity", () => {
        expect(errorsOf(profileIdentitySchema, valid)).toEqual({});
    });

    it("requires name, email, role, phone and location", () => {
        const errors = errorsOf(profileIdentitySchema, {
            ...valid,
            name: "",
            email: "",
            role: "",
            phone: "",
            location: "",
        });
        expect(errors).toEqual({
            name: "Enter your name.",
            email: "Enter your email address.",
            role: "Enter your current role.",
            phone: "Enter your phone number.",
            location: "Enter your location.",
        });
    });

    it.each([
        ["+91 98765 43210", true],
        ["555-0100", true],
        ["1234567", true],
        ["123456", false],
        ["1".repeat(15), true],
        ["1".repeat(16), false],
        ["call me", false],
    ])("phone %j valid=%s", (phone, ok) => {
        const errors = errorsOf(profileIdentitySchema, { ...valid, phone });
        if (ok) expect(errors).toEqual({});
        else expect(errors).toEqual({ phone: "Enter a valid phone number." });
    });

    it.each([
        ["role", 80, "Keep the role under 80 characters."],
        ["headline", 120, "Keep the headline under 120 characters."],
        ["location", 120, "Keep the location under 120 characters."],
        ["summary", 800, "Keep the summary under 800 characters."],
    ])("caps %s at %i characters", (field, max, message) => {
        expect(errorsOf(profileIdentitySchema, { ...valid, [field]: "x".repeat(max) })).toEqual({});
        expect(errorsOf(profileIdentitySchema, { ...valid, [field]: "x".repeat(max + 1) })).toEqual({
            [field]: message,
        });
    });

    it("counts length after trimming", () => {
        expect(errorsOf(profileIdentitySchema, { ...valid, role: `  ${"x".repeat(80)}  ` })).toEqual({});
    });
});

describe("educationSchema", () => {
    it("builds initial values from an entry, splitting dates", () => {
        expect(
            educationInitialValues({
                degree: "BSc",
                institution: "Example University",
                location: "Springfield",
                start: "Sep 2010",
                end: "2014",
            })
        ).toEqual({
            degree: "BSc",
            institution: "Example University",
            location: "Springfield",
            startMonth: "Sep",
            startYear: "2010",
            endMonth: "",
            endYear: "2014",
        });
    });

    it("builds empty initial values for a new entry", () => {
        expect(educationInitialValues()).toEqual({
            degree: "",
            institution: "",
            location: "",
            startMonth: "",
            startYear: "",
            endMonth: "",
            endYear: "",
        });
    });

    it("requires degree and institution", () => {
        expect(errorsOf(educationSchema, educationInitialValues())).toEqual({
            degree: "Enter the degree or qualification.",
            institution: "Enter the institution.",
        });
    });

    it("accepts an empty year but rejects one that is not four digits", () => {
        const base = { ...educationInitialValues(), degree: "BSc", institution: "Example University" };
        expect(errorsOf(educationSchema, base)).toEqual({});
        expect(errorsOf(educationSchema, { ...base, startYear: "10", endYear: "20145" })).toEqual({
            startYear: "Use a four-digit year.",
            endYear: "Use a four-digit year.",
        });
    });
});

describe("experienceSchema", () => {
    it("builds initial values with one empty bullet for a new role", () => {
        expect(experienceInitialValues()).toEqual({
            title: "",
            company: "",
            location: "",
            startMonth: "",
            startYear: "",
            endMonth: "",
            endYear: "",
            current: false,
            bullets: [""],
            projects: [],
        });
    });

    it("copies bullets rather than sharing the entry's array", () => {
        const entry = { bullets: ["Shipped a thing"], start: "Jan 2020", end: "Present", current: true };
        const values = experienceInitialValues(entry);
        expect(values.bullets).toEqual(["Shipped a thing"]);
        expect(values.bullets).not.toBe(entry.bullets);
        expect(values.current).toBe(true);
        expect(values.startMonth).toBe("Jan");
        // "Present" is not a month/year, so both end parts stay empty.
        expect(values.endMonth).toBe("");
        expect(values.endYear).toBe("");
    });

    it("requires title and company", () => {
        expect(errorsOf(experienceSchema, experienceInitialValues())).toEqual({
            title: "Enter the job title.",
            company: "Enter the company.",
        });
    });

    it("validates years", () => {
        const base = { ...experienceInitialValues(), title: "Engineer", company: "Example Corp" };
        expect(errorsOf(experienceSchema, { ...base, startYear: "abcd" })).toEqual({
            startYear: "Use a four-digit year.",
        });
    });
});

describe("certificationSchema", () => {
    it("reads month and year out of the stored year field", () => {
        expect(certificationInitialValues({ name: "Cert", issuer: "Issuer", year: "May 2022" })).toEqual({
            name: "Cert",
            issuer: "Issuer",
            month: "May",
            year: "2022",
        });
    });

    it("requires name and issuer, and a four-digit year if any", () => {
        expect(errorsOf(certificationSchema, { ...certificationInitialValues(), year: "22" })).toEqual({
            name: "Enter the certification name.",
            issuer: "Enter the issuer.",
            year: "Use a four-digit year.",
        });
    });
});

describe("skillGroupSchema", () => {
    it("starts empty", () => {
        expect(skillGroupInitialValues).toEqual({ name: "" });
    });

    it("requires a name", () => {
        expect(errorsOf(skillGroupSchema([]), { name: "  " })).toEqual({ name: "Enter a group name." });
    });

    it("refuses a group name already taken", () => {
        expect(errorsOf(skillGroupSchema(["Languages"]), { name: "Languages" })).toEqual({
            name: "That group already exists.",
        });
        expect(errorsOf(skillGroupSchema(["Languages"]), { name: " Languages " })).toEqual({
            name: "That group already exists.",
        });
        expect(errorsOf(skillGroupSchema(["Languages"]), { name: "Frameworks" })).toEqual({});
    });
});
