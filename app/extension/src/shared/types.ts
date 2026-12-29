/** The API's response shapes, as the `models.py` of each server module defines them. */

export interface Link {
    label: string;
    value: string;
}

export interface AccountRead {
    id: string;
    name: string;
    email: string;
    role: string;
}

export interface LoginResult {
    accessToken: string;
    refreshToken: string;
    account: AccountRead;
}

export interface ProfileRead {
    id: string;
    userId: string;
    headline: string;
    phone: string;
    location: string;
    summary: string;
    links: Link[];
}

export interface ExperienceRead {
    id: string;
    title: string;
    company: string;
    location: string | null;
    start: string;
    end: string | null;
    current: boolean;
    bullets: string[];
    projects: { name: string; bullets: string[] }[];
}

/** The profile entries one job's resume words differently, each under its profile entry's id. */
export interface TailoredProfile {
    work: ExperienceRead[];
    skill: SkillRead[];
}

export interface EducationRead {
    id: string;
    degree: string;
    institution: string;
    location: string | null;
    start: string | null;
    end: string | null;
}

export interface SkillRead {
    id: string;
    name: string;
    items: string[];
}

export interface CertificationRead {
    id: string;
    name: string;
    issuer: string;
    year: string | null;
}

export interface UserProfile {
    id: string;
    name: string;
    email: string;
    role: string;
    profile: ProfileRead | null;
    work: ExperienceRead[];
    education: EducationRead[];
    skill: SkillRead[];
    certification: CertificationRead[];
}

export interface AnswerBankEntry {
    key: string;
    question: string;
    answer: string;
    tags: string[];
    usedCount: number;
}

export type AtsPlatform = "workday" | "greenhouse" | "lever" | "linkedin_easy_apply" | "other";

export type ApplicationStatus =
    | "staged"
    | "applied"
    | "viewed"
    | "interview"
    | "offer"
    | "rejected"
    | "withdrawn";

/** FR-5.4 — what went into one field, and where the value came from. */
export interface FieldFill {
    selector: string;
    label: string;
    value: string;
    source: "profile" | "answer_bank" | "llm_fallback";
    highlighted: boolean;
}

export interface ScreeningAnswer {
    /** The extension's own key, so two fields asking one question stay two. The
     * server does not store it. */
    selector?: string;
    question: string;
    answer: string | null;
    answeredByUser: boolean;
}

export interface ApplicationRead {
    id: string;
    jobId: string;
    resumeId: string;
    texPath: string;
    ats: AtsPlatform;
    applyUrl: string | null;
    status: ApplicationStatus;
    fieldsFilled: FieldFill[];
    screeningAnswers: ScreeningAnswer[];
    approvedByUser: boolean;
    stagedAt: string;
    submittedAt: string | null;
    needs_answer: number;
}

export interface JobRead {
    id: string;
    title: string;
    company: string;
    location: string;
    workMode: string | null;
    salaryText: string | null;
    listingUrl: string | null;
    status: string;
}

export interface Address {
    line1: string | null;
    line2: string | null;
    city: string | null;
    state: string | null;
    postalCode: string | null;
    country: string | null;
}

export interface Demographics {
    gender: string | null;
    race: string | null;
    veteranStatus: string | null;
    disabilityStatus: string | null;
}

/** The standing answers a form asks for and a resume never carries. Reads back
 * with every field null until the user saves it. */
export interface ApplicantProfile {
    address: Address;
    demographics: Demographics;
    totalExperienceYears: number | null;
    noticePeriod: string | null;
    earliestStartDate: string | null;
    currentSalary: string | null;
    expectedSalary: string | null;
    workAuthorization: string | null;
    requiresSponsorship: boolean | null;
    willingToRelocate: boolean | null;
    howHeard: string | null;
    referredBy: string | null;
}

export type CaptureRegion = "main" | "article" | "heuristic" | "body";

/** What the extension POSTs to `/capture`. Mirrors `CaptureCreate`. */
export interface CapturePayload {
    url: string;
    pageTitle: string;
    markdown: string;
    region: CaptureRegion;
    textLength: number;
    links: string[];
}

export interface CaptureCreated {
    id: string;
    duplicate: boolean;
}

/** What the AI tier made of a stored capture: the job, or why there is none. */
export interface CaptureProcessed {
    parsed: boolean;
    jobId: string | null;
    duplicate: boolean;
    title: string | null;
    company: string | null;
    technologies: number;
    reason: string | null;
}
