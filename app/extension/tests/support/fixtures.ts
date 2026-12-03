import type { FillData } from "@/shared/messages";
import type {
    AnswerBankEntry,
    ApplicantProfile,
    ApplicationRead,
    JobRead,
    LoginResult,
    UserProfile,
} from "@/shared/types";

export function makeProfile(overrides: Partial<UserProfile> = {}): UserProfile {
    return {
        id: "u1",
        name: "Test Applicant",
        email: "applicant@example.com",
        role: "Software Engineer",
        profilePicture: null,
        profile: {
            id: "p1",
            userId: "u1",
            headline: "Backend engineer",
            phone: "+1 555 0100",
            location: "Springfield",
            summary: "Builds APIs.",
            links: [
                { label: "LinkedIn", value: "https://linkedin.example/in/test-applicant" },
                { label: "GitHub", value: "https://github.example/test-applicant" },
                { label: "Portfolio", value: "https://applicant.example.dev" },
            ],
        },
        work: [
            {
                id: "w1",
                title: "Senior Engineer",
                company: "Example Corp",
                location: null,
                start: "2020-01",
                end: null,
                current: true,
                bullets: [],
            },
        ],
        education: [
            {
                id: "e1",
                degree: "BSc Computer Science",
                institution: "Example University",
                location: null,
                start: "2012",
                end: "2016-06",
            },
        ],
        skill: [],
        certification: [],
        ...overrides,
    };
}

export function makeApplicant(overrides: Partial<ApplicantProfile> = {}): ApplicantProfile {
    return {
        address: {
            line1: "1 Test Street",
            line2: null,
            city: "Springfield",
            state: "Test State",
            postalCode: "00000",
            country: "Testland",
        },
        demographics: { gender: null, race: null, veteranStatus: null, disabilityStatus: null },
        totalExperienceYears: 8,
        noticePeriod: "30 days",
        earliestStartDate: null,
        currentSalary: null,
        expectedSalary: null,
        workAuthorization: "Yes",
        requiresSponsorship: false,
        willingToRelocate: true,
        howHeard: null,
        referredBy: null,
        ...overrides,
    };
}

export function makeEntry(overrides: Partial<AnswerBankEntry> = {}): AnswerBankEntry {
    return {
        key: "notice_period",
        question: "What is your notice period?",
        answer: "Two weeks",
        tags: [],
        usedCount: 1,
        ...overrides,
    };
}

export function makeFillData(overrides: Partial<FillData> = {}): FillData {
    return {
        profile: makeProfile(),
        applicant: makeApplicant(),
        answerBank: [],
        resume: null,
        tracked: false,
        ...overrides,
    };
}

export function makeApplication(overrides: Partial<ApplicationRead> = {}): ApplicationRead {
    return {
        id: "app-1",
        jobId: "job-1",
        resumeId: "r1",
        texPath: "out/job-1.tex",
        ats: "greenhouse",
        applyUrl: "https://boards.greenhouse.io/examplecorp/jobs/4001",
        status: "staged",
        fieldsFilled: [],
        screeningAnswers: [],
        approvedByUser: true,
        stagedAt: "2026-01-01T00:00:00Z",
        submittedAt: null,
        needs_answer: 0,
        ...overrides,
    };
}

export function makeJob(overrides: Partial<JobRead> = {}): JobRead {
    return {
        id: "job-1",
        title: "Platform Engineer",
        company: { name: "Example Corp", industry: null, site: null },
        location: "Remote",
        workMode: "remote",
        salaryText: null,
        status: "new",
        ...overrides,
    };
}

export function makeLogin(overrides: Partial<LoginResult> = {}): LoginResult {
    return {
        accessToken: "access-1",
        refreshToken: "refresh-1",
        account: {
            id: "a1",
            name: "Test Applicant",
            email: "applicant@example.com",
            role: "user",
            profilePicture: null,
        },
        ...overrides,
    };
}

/** A minimal fetch Response, enough for api.ts. */
export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
    return new Response(status === 204 ? null : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json", ...headers },
    });
}
