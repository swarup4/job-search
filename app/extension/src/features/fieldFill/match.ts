import { lookup } from "@/features/answerBank";
import type { ScannedField } from "@/features/fieldFill/scan";
import type { AnswerBankEntry, ApplicantProfile, ExperienceRead, UserProfile } from "@/shared/types";

/**
 * The question a field is asking, named. Anything not on this list, and anything
 * on it with nothing in the profile to answer it, becomes a pending question —
 * never a guess. The profile holds no cover letter, work authorisation or EEO
 * data, so those resolve from the answer bank alone.
 */
export type AnswerKey =
    | "firstName"
    | "lastName"
    | "fullName"
    | "email"
    | "phone"
    | "location"
    | "linkedin"
    | "github"
    | "portfolio"
    | "currentCompany"
    | "currentTitle"
    | "roleDescription"
    | "skills"
    | "headline"
    | "summary"
    | "coverLetter"
    | "school"
    | "degree"
    | "fieldOfStudy"
    | "gradYear"
    | "yearsExperience"
    | "noticePeriod"
    | "currentSalary"
    | "expectedSalary"
    | "workAuthorization"
    | "sponsorship"
    | "relocate"
    | "startDate"
    | "howHeard"
    | "referral"
    | "addressLine1"
    | "addressLine2"
    | "city"
    | "state"
    | "postalCode"
    | "country"
    | "gender"
    | "race"
    | "veteran"
    | "disability";

/** Ordered: the first pattern that matches wins, so narrow questions are listed
 * ahead of the broad ones they would otherwise be swallowed by. */
const RULES: { key: AnswerKey; patterns: RegExp[] }[] = [
    { key: "lastName", patterns: [/^(last|family|sur)\s?name$/, /\blast name\b/, /\bsurname\b/] },
    { key: "firstName", patterns: [/^(first|given|fore)\s?name$/, /\bfirst name\b/, /\bgiven name\b/] },
    { key: "fullName", patterns: [/^(full |your |legal |candidate |applicant )?name$/, /\bfull name\b/] },
    { key: "email", patterns: [/\be-?mail\b/] },
    { key: "phone", patterns: [/\b(phone|mobile|cell|telephone)\b/, /\bcontact number\b/] },
    { key: "linkedin", patterns: [/\blinked ?in\b/] },
    { key: "github", patterns: [/\bgit ?hub\b/] },
    { key: "portfolio", patterns: [/\b(portfolio|personal (site|website)|website|blog)\b/] },
    { key: "expectedSalary", patterns: [/\b(expected|desired|target)\b.*\b(salary|ctc|compensation|pay)\b/] },
    { key: "currentSalary", patterns: [/\b(current|present)\b.*\b(salary|ctc|compensation|pay)\b/, /^(salary|ctc)$/] },
    { key: "noticePeriod", patterns: [/\bnotice period\b/, /\bnotice\b/] },
    // Ahead of company and title: "responsibilities in your current role" is not asking for a title.
    { key: "roleDescription", patterns: [/^(role|job|position|work) (description|responsibilities|duties)$/, /^((key|main|primary) )?(responsibilities|duties)$/, /\b(responsibilities|duties)\b.*\b(current|present|recent)\b/, /\b(current|present|recent)\b.*\b(responsibilities|duties)\b/, /\bdescribe your (current|present|most recent) (role|job|position)\b/] },
    // The whole list only: "describe your communication skills" is a question of its own.
    { key: "skills", patterns: [/^(please )?((list|enter|add|your|all|key|top|core|main|primary|relevant|technical|professional) )*(skills|skill ?set)$/] },
    { key: "currentCompany", patterns: [/\b(current|present|recent)\b.*\b(company|employer|organi[sz]ation)\b/, /^(company|employer|organi[sz]ation)( name)?$/] },
    { key: "currentTitle", patterns: [/\b(current|present|recent)\b.*\b(title|role|position|designation)\b/, /^(job )?(title|role|position|designation)$/] },
    { key: "headline", patterns: [/\bheadline\b/] },
    { key: "coverLetter", patterns: [/\bcover letter\b/, /\bwhy do you want\b/, /\bwhy are you interested\b/] },
    { key: "summary", patterns: [/\b(summary|about (you|yourself)|tell us about)\b/, /\badditional information\b/] },
    { key: "fieldOfStudy", patterns: [/\b(field of study|major|discipline|speciali[sz]ation|stream)\b/] },
    { key: "degree", patterns: [/\bdegree\b/, /\bqualification\b/] },
    { key: "school", patterns: [/\b(school|university|college|institution|institute)\b/] },
    { key: "gradYear", patterns: [/\b(graduation|grad)\b.*\b(year|date)\b/, /\byear of (graduation|passing)\b/] },
    // Total years only: "years of Kubernetes experience" or "experience with Go" asks for a
    // per-skill number the profile does not hold.
    { key: "yearsExperience", patterns: [/\b(years|yrs)( (of|total|overall|professional|relevant|work|industry))* experience\b(?!.*\b(with|in|using)\b)/, /\b(total|overall) experience\b/] },
    // Ahead of sponsorship: "authorized to work without visa sponsorship" asks about authorization.
    { key: "workAuthorization", patterns: [/\b(authori[sz]ed to work|right to work|legally (able|authori[sz]ed))\b/] },
    { key: "sponsorship", patterns: [/\bsponsor(ship)?\b/, /\bvisa\b/] },
    { key: "workAuthorization", patterns: [/\b(work authori[sz]ation|work permit)\b/] },
    { key: "relocate", patterns: [/\brelocat/] },
    { key: "startDate", patterns: [/\b(start date|earliest start|when can you|availab(le|ility) to (start|join))\b/, /\bjoining date\b/] },
    { key: "howHeard", patterns: [/\bhow did you (hear|find|learn)\b/, /\b(how|where) did you hear about\b/] },
    { key: "referral", patterns: [/\brefer(r?al|red by)\b/] },
    { key: "gender", patterns: [/\bgender\b/] },
    { key: "race", patterns: [/\b(race|ethnicity|hispanic|latino)\b/] },
    { key: "veteran", patterns: [/\bveteran\b/, /\bmilitary\b/] },
    { key: "disability", patterns: [/\bdisabilit/] },
    { key: "addressLine2", patterns: [/\b(address line 2|address 2|apt|apartment|suite|unit)\b/] },
    { key: "addressLine1", patterns: [/\b(address line 1|address 1|street address|street)\b/, /^address$/] },
    { key: "postalCode", patterns: [/\b(zip|postal)\b/] },
    { key: "city", patterns: [/^(city|town)$/, /\bcity\b/] },
    { key: "state", patterns: [/^(state|province|region|county)$/, /\bstate \/ province\b/] },
    { key: "country", patterns: [/^country$/, /\bcountry\b/] },
    { key: "location", patterns: [/\b(location|address|based)\b/, /\bwhere are you\b/] },
];

export function canonicalKey(fieldKey: string): AnswerKey | null {
    for (const rule of RULES) {
        if (rule.patterns.some((pattern) => pattern.test(fieldKey))) return rule.key;
    }
    return null;
}

function currentRole(profile: UserProfile) {
    return profile.work.find((role) => role.current) ?? profile.work[0] ?? null;
}

/** The role a description box belongs to, named by the company and title fields above it.
 * Forms repeat this block once per job, so anything short of one clear match is no role. */
function describedRole(field: ScannedField, fields: ScannedField[], profile: UserProfile) {
    const above = fields.slice(0, Math.max(fields.indexOf(field), 0)).reverse();
    const shown = (key: AnswerKey): string | null => {
        const el = above.find((other) => canonicalKey(other.key) === key)?.el;
        return el ? comparable(String((el as HTMLInputElement).value ?? "")) : null;
    };
    const company = shown("currentCompany");
    const title = shown("currentTitle");
    if (company === null && title === null) return currentRole(profile);

    const matches = profile.work.filter(
        (role) =>
            (company === null || comparable(role.company) === company) &&
            (title === null || comparable(role.title) === title),
    );
    return matches.length === 1 ? (matches[0] ?? null) : null;
}

function comparable(text: string): string {
    return text.trim().toLowerCase();
}

function descriptionOf(role: ExperienceRead | null): string | null {
    if (!role) return null;
    const list = (bullets: string[]) => bullets.map((bullet) => `• ${bullet}`);
    const lines = [
        ...list(role.bullets),
        ...role.projects.flatMap((project) => [project.name, ...list(project.bullets)]),
    ];
    return lines.join("\n") || null;
}

/** The two answers tailoring changes. Text boxes only: matched against a list of options,
 * text this long would pick one by a coincidence of words. */
function fromResume(
    key: AnswerKey,
    field: ScannedField,
    fields: ScannedField[],
    profile: UserProfile,
): string | null {
    if (key === "roleDescription" && field.kind === "textarea") {
        return descriptionOf(describedRole(field, fields, profile));
    }
    if (key === "skills" && (field.kind === "textarea" || field.kind === "text")) {
        return profile.skill.flatMap((group) => group.items).join(", ") || null;
    }
    return null;
}

function linkMatching(profile: UserProfile, pattern: RegExp): string | null {
    const link = profile.profile?.links.find(
        (candidate) => pattern.test(candidate.label) || pattern.test(candidate.value),
    );
    return link?.value ?? null;
}

function nameParts(name: string): { first: string | null; last: string | null } {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return { first: null, last: null };
    if (parts.length === 1) return { first: parts[0] ?? null, last: null };
    return { first: parts[0] ?? null, last: parts[parts.length - 1] ?? null };
}

/** What the profile can answer on its own. `null` means the profile does not
 * hold it, which is a pending question rather than something to improvise. */
export function fromProfile(key: AnswerKey, profile: UserProfile): string | null {
    const details = profile.profile;
    const role = currentRole(profile);
    const school = profile.education[0] ?? null;

    switch (key) {
        case "fullName":
            return profile.name || null;
        case "firstName":
            return nameParts(profile.name).first;
        case "lastName":
            return nameParts(profile.name).last;
        case "email":
            return profile.email || null;
        case "phone":
            return details?.phone || null;
        case "location":
            return details?.location || null;
        case "headline":
            return details?.headline || profile.role || null;
        case "summary":
            return details?.summary || null;
        case "linkedin":
            return linkMatching(profile, /linked ?in/i);
        case "github":
            return linkMatching(profile, /git ?hub/i);
        case "portfolio":
            return linkMatching(profile, /portfolio|website|\.dev|\.me|blog/i);
        case "currentCompany":
            return role?.company ?? null;
        case "currentTitle":
            return role?.title ?? null;
        case "school":
            return school?.institution ?? null;
        case "degree":
            return school?.degree ?? null;
        case "gradYear":
            return /\b(19|20)\d{2}\b/.exec(school?.end ?? "")?.[0] ?? null;
        default:
            return null;
    }
}

function yesNo(value: boolean | null): string | null {
    return value === null ? null : value ? "Yes" : "No";
}

/**
 * The standing answers, which is where everything a resume does not carry lives:
 * work authorisation, notice period, salary, EEO. Anything still null here is a
 * question the user has not answered yet, and stays one.
 */
export function fromApplicant(key: AnswerKey, applicant: ApplicantProfile): string | null {
    const { address, demographics } = applicant;

    switch (key) {
        case "addressLine1":
            return address.line1;
        case "addressLine2":
            return address.line2;
        case "city":
            return address.city;
        case "state":
            return address.state;
        case "postalCode":
            return address.postalCode;
        case "country":
            return address.country;
        case "location":
            return [address.city, address.state, address.country].filter(Boolean).join(", ") || null;
        case "yearsExperience":
            return applicant.totalExperienceYears === null
                ? null
                : String(applicant.totalExperienceYears);
        case "noticePeriod":
            return applicant.noticePeriod;
        case "startDate":
            return applicant.earliestStartDate;
        case "currentSalary":
            return applicant.currentSalary;
        case "expectedSalary":
            return applicant.expectedSalary;
        case "workAuthorization":
            return applicant.workAuthorization;
        case "sponsorship":
            return yesNo(applicant.requiresSponsorship);
        case "relocate":
            return yesNo(applicant.willingToRelocate);
        case "howHeard":
            return applicant.howHeard;
        case "referral":
            return applicant.referredBy;
        case "gender":
            return demographics.gender;
        case "race":
            return demographics.race;
        case "veteran":
            return demographics.veteranStatus;
        case "disability":
            return demographics.disabilityStatus;
        default:
            return null;
    }
}

export interface Resolution {
    value: string;
    source: "profile" | "answer_bank";
    key: AnswerKey | null;
}

/**
 * An exact answer-bank hit outranks the profile — the user wrote it for this
 * question. A fuzzy hit ranks below, so "location" does not lose to a stored
 * answer that merely shares words with it.
 */
export function resolve(
    field: ScannedField,
    profile: UserProfile,
    applicant: ApplicantProfile,
    bank: AnswerBankEntry[],
    fields: ScannedField[] = [],
): Resolution | null {
    const key = canonicalKey(field.key);

    const match = lookup(bank, field.key, key);
    if (match?.exact) return { value: match.entry.answer, source: "answer_bank", key };

    if (key) {
        // Standing answers first: `city` is a form field, `profile.location` is a
        // resume line, and only one of them belongs in a box labelled City.
        const stored = fromApplicant(key, applicant);
        if (stored) return { value: stored, source: "profile", key };

        const derived = fromProfile(key, profile) ?? fromResume(key, field, fields, profile);
        if (derived) return { value: derived, source: "profile", key };
    }

    if (match) return { value: match.entry.answer, source: "answer_bank", key };

    return null;
}
