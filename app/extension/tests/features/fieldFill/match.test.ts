import { describe, expect, it } from "vitest";

import { canonicalKey, fromApplicant, fromProfile, resolve } from "@/features/fieldFill/match";
import { normalize } from "@/features/fieldFill/label";
import type { ScannedField } from "@/features/fieldFill/scan";

import { makeApplicant, makeEntry, makeProfile } from "../../support/fixtures";

function field(label: string): ScannedField {
    const el = document.createElement("input");
    return {
        el,
        group: [],
        kind: "text",
        label,
        key: normalize(label),
        selector: "#x",
        options: [],
        prefilled: false,
    };
}

describe("canonicalKey", () => {
    it.each([
        ["First Name", "firstName"],
        ["Given name", "firstName"],
        ["Last Name", "lastName"],
        ["Surname", "lastName"],
        ["Full name", "fullName"],
        ["Name", "fullName"],
        ["Email address", "email"],
        ["Mobile phone", "phone"],
        ["LinkedIn Profile", "linkedin"],
        ["GitHub URL", "github"],
        ["Website", "portfolio"],
        ["Expected salary", "expectedSalary"],
        ["Current CTC", "currentSalary"],
        ["Notice period", "noticePeriod"],
        ["Current company", "currentCompany"],
        ["Current job title", "currentTitle"],
        ["Cover letter", "coverLetter"],
        ["Role Description", "roleDescription"],
        ["Key responsibilities", "roleDescription"],
        ["What are your responsibilities in your current role?", "roleDescription"],
        ["Skills", "skills"],
        ["Please list your technical skills", "skills"],
        ["School", "school"],
        ["Degree", "degree"],
        ["Total years of experience", "yearsExperience"],
        ["Will you now or in the future require visa sponsorship?", "sponsorship"],
        ["Are you legally authorized to work in this country?", "workAuthorization"],
        ["Are you legally authorized to work in the US without visa sponsorship?", "workAuthorization"],
        ["Do you require sponsorship for work authorization?", "sponsorship"],
        ["How many years of experience do you have?", "yearsExperience"],
        ["Years of relevant work experience", "yearsExperience"],
        ["When are you available to start?", "startDate"],
        ["Are you willing to relocate?", "relocate"],
        ["How did you hear about us?", "howHeard"],
        ["Were you referred by an employee?", "referral"],
        ["Gender", "gender"],
        ["Veteran status", "veteran"],
        ["Disability status", "disability"],
        ["Address line 2", "addressLine2"],
        ["Street address", "addressLine1"],
        ["Zip code", "postalCode"],
        ["City", "city"],
        ["State", "state"],
        ["Country", "country"],
        ["Location", "location"],
    ])("%s → %s", (label, key) => {
        expect(canonicalKey(normalize(label))).toBe(key);
    });

    it.each([
        "Describe a time you failed",
        "Describe your communication skills",
        "Does your experience match the job description?",
        "Years of experience with Kubernetes",
        "Years of Kubernetes experience",
        "How many years of experience do you have in React?",
        "Are you available on-site 3 days a week?",
    ])("returns null for a question it does not know: %s", (label) => {
        expect(canonicalKey(normalize(label))).toBeNull();
    });
});

describe("fromProfile", () => {
    const profile = makeProfile();

    it("answers identity and history questions from the profile", () => {
        expect(fromProfile("fullName", profile)).toBe("Test Applicant");
        expect(fromProfile("firstName", profile)).toBe("Test");
        expect(fromProfile("lastName", profile)).toBe("Applicant");
        expect(fromProfile("email", profile)).toBe("applicant@example.com");
        expect(fromProfile("phone", profile)).toBe("+1 555 0100");
        expect(fromProfile("linkedin", profile)).toBe("https://linkedin.example/in/test-applicant");
        expect(fromProfile("github", profile)).toBe("https://github.example/test-applicant");
        expect(fromProfile("currentCompany", profile)).toBe("Example Corp");
        expect(fromProfile("currentTitle", profile)).toBe("Senior Engineer");
        expect(fromProfile("school", profile)).toBe("Example University");
        expect(fromProfile("gradYear", profile)).toBe("2016");
    });

    it("returns null for what the profile does not hold, never a guess", () => {
        expect(fromProfile("coverLetter", profile)).toBeNull();
        expect(fromProfile("workAuthorization", profile)).toBeNull();
        expect(fromProfile("lastName", makeProfile({ name: "Mononym" }))).toBeNull();
        expect(fromProfile("phone", makeProfile({ profile: null }))).toBeNull();
    });
});

describe("fromApplicant", () => {
    it("answers standing questions and maps booleans to Yes/No", () => {
        const applicant = makeApplicant();
        expect(fromApplicant("city", applicant)).toBe("Springfield");
        expect(fromApplicant("yearsExperience", applicant)).toBe("8");
        expect(fromApplicant("sponsorship", applicant)).toBe("No");
        expect(fromApplicant("relocate", applicant)).toBe("Yes");
        expect(fromApplicant("location", applicant)).toBe("Springfield, Test State, Testland");
    });

    it("leaves unanswered standing questions null", () => {
        const applicant = makeApplicant({ requiresSponsorship: null, totalExperienceYears: null });
        expect(fromApplicant("sponsorship", applicant)).toBeNull();
        expect(fromApplicant("yearsExperience", applicant)).toBeNull();
        expect(fromApplicant("gender", applicant)).toBeNull();
        expect(fromApplicant("email", applicant)).toBeNull();
    });
});

describe("resolve", () => {
    const profile = makeProfile();
    const applicant = makeApplicant();

    it("prefers an exact answer-bank hit over the profile", () => {
        const bank = [makeEntry({ key: "email", question: "Email", answer: "other@example.com" })];
        expect(resolve(field("Email"), profile, applicant, bank)).toEqual({
            value: "other@example.com",
            source: "answer_bank",
            key: "email",
        });
    });

    it("prefers a standing answer over the profile for the same key", () => {
        expect(resolve(field("Location"), profile, applicant, [])).toEqual({
            value: "Springfield, Test State, Testland",
            source: "profile",
            key: "location",
        });
    });

    it("falls back to the profile", () => {
        expect(resolve(field("Last name"), profile, applicant, [])?.value).toBe("Applicant");
    });

    it("uses a fuzzy answer-bank match only when nothing stored answers it", () => {
        const bank = [makeEntry({ key: "why_us", question: "Why do you want to join Example Corp?", answer: "Mission" })];
        expect(resolve(field("Why do you want to join Example Corp today?"), profile, applicant, bank)).toEqual({
            value: "Mission",
            source: "answer_bank",
            key: "coverLetter",
        });
    });

    it("returns null — a pending question — when nothing answers it", () => {
        expect(resolve(field("Describe a time you failed"), profile, applicant, [])).toBeNull();
        expect(resolve(field("Cover letter"), profile, applicant, [])).toBeNull();
    });
});
