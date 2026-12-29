import { AI_URL, API_URL } from "@/shared/config";
import { clearSession, readAccessToken, readPersisted, writeSession } from "@/shared/session";
import type {
    AnswerBankEntry,
    ApplicantProfile,
    ApplicationRead,
    ApplicationStatus,
    CaptureCreated,
    CapturePayload,
    CaptureProcessed,
    FieldFill,
    JobRead,
    LoginResult,
    ScreeningAnswer,
    TailoredProfile,
    UserProfile,
} from "@/shared/types";

/**
 * The only place that talks to the API, and it runs in the service worker alone.
 * A content script sits in the application page's world; giving it the token, or
 * the fetch, would hand both to whatever else that page is running.
 */

export class ApiError extends Error {
    constructor(
        message: string,
        readonly status: number | null = null,
        /** Which call failed. Without it a 422 names a field and leaves you to
         * guess which of a dozen requests carried it. */
        readonly path: string | null = null,
    ) {
        super(path ? `${message} (${path})` : message);
        this.name = "ApiError";
    }
}

/** FastAPI puts a domain error in `detail` as a string, and a 422 as an array. */
function messageFrom(body: unknown, status: number): string {
    const detail = (body as { detail?: unknown } | null)?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
        return detail
            .map((item: { loc?: unknown[]; msg?: string }) => {
                const field = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : null;
                return field ? `${field}: ${item.msg}` : (item.msg ?? "invalid");
            })
            .join("; ");
    }
    return `The API returned ${status}.`;
}

async function send(
    path: string,
    init: RequestInit,
    token: string | null,
    base: string = API_URL,
): Promise<Response> {
    const headers = new Headers(init.headers);
    if (init.body) headers.set("Content-Type", "application/json");
    if (token) headers.set("Authorization", `Bearer ${token}`);

    try {
        return await fetch(`${base}${path}`, { ...init, headers });
    } catch {
        throw new ApiError(`Cannot reach ${base}. Is the server running?`, null, path);
    }
}

/** A 401 means the 60-minute access token expired; swap it and retry once. */
async function refreshed(): Promise<string | null> {
    const persisted = await readPersisted();
    if (!persisted) return null;

    const response = await send(
        "/account/refresh",
        { method: "POST", body: JSON.stringify({ refreshToken: persisted.refreshToken }) },
        null,
    );
    if (!response.ok) {
        await clearSession();
        return null;
    }

    const result = (await response.json()) as LoginResult;
    await writeSession(result);
    return result.accessToken;
}

async function request<T>(
    path: string,
    init: RequestInit = {},
    authed = true,
    base: string = API_URL,
): Promise<T> {
    let token = authed ? await readAccessToken() : null;
    let response = await send(path, init, token, base);

    if (response.status === 401 && authed) {
        token = await refreshed();
        if (!token) throw new ApiError("Sign in again.", 401, path);
        response = await send(path, init, token, base);
    }

    if (!response.ok) {
        const body = await response.json().catch(() => null);
        const method = init.method ?? "GET";
        // Shows up in the service worker console, which is the only place a
        // failing call is visible when the popup has already closed.
        console.error(`JobPilot API ${method} ${path} -> ${response.status}`, body);
        throw new ApiError(
            messageFrom(body, response.status),
            response.status,
            `${method} ${path}`,
        );
    }

    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
}

export async function login(email: string, password: string): Promise<LoginResult> {
    const result = await request<LoginResult>(
        "/account/login",
        { method: "POST", body: JSON.stringify({ email, password }) },
        false,
    );
    await writeSession(result);
    return result;
}

export function getProfile(): Promise<UserProfile> {
    return request<UserProfile>("/profile/getProfile");
}

/** Null when the resume has none: one tailored before these were kept. */
export async function getTailoredProfile(resumeId: string): Promise<TailoredProfile | null> {
    try {
        return await request<TailoredProfile>(`/tailored-profile/getTailoredProfile/${resumeId}`);
    } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
    }
}

export function getApplicant(): Promise<ApplicantProfile> {
    return request<ApplicantProfile>("/application/applicant");
}

export function getAnswerBank(): Promise<AnswerBankEntry[]> {
    return request<AnswerBankEntry[]>("/application/answer-bank");
}

/** The user's own panel answers, kept so the next form asking the same question is filled. */
export function saveAnswers(answers: { question: string; answer: string }[]): Promise<AnswerBankEntry[]> {
    return request<AnswerBankEntry[]>("/application/saveAnswers", {
        method: "POST",
        body: JSON.stringify({ answers }),
    });
}

export function listStaged(): Promise<ApplicationRead[]> {
    return request<ApplicationRead[]>("/application?status=staged");
}

export function getJob(jobId: string): Promise<JobRead> {
    return request<JobRead>(`/job/getJob/${jobId}`);
}

export function recordFill(
    applicationId: string,
    fieldsFilled: FieldFill[],
    screeningAnswers: ScreeningAnswer[],
): Promise<ApplicationRead> {
    return request<ApplicationRead>(`/application/fill/${applicationId}`, {
        method: "POST",
        body: JSON.stringify({ fieldsFilled, screeningAnswers }),
    });
}

export function setStatus(
    applicationId: string,
    status: ApplicationStatus,
    note: string | null,
    confirmedByUser: boolean,
): Promise<ApplicationRead> {
    return request<ApplicationRead>(`/application/status/${applicationId}`, {
        method: "PATCH",
        body: JSON.stringify({ status, note, confirmedByUser }),
    });
}

/**
 * The job's tailored resume, or the base one with no job, compiled; base64 so it
 * survives `chrome.runtime` messaging.
 * The content script cannot fetch this itself: its origin is the ATS page, which
 * the API's CORS list does not include.
 */
export async function getResumePdf(jobId: string | null): Promise<{ name: string; base64: string }> {
    const token = await readAccessToken();
    const path = jobId ? `/resume/pdf/${jobId}` : "/resume/base/pdf";
    const response = await send(path, {}, token);
    if (!response.ok) {
        throw new ApiError(`No ${jobId ? "tailored" : "base"} resume to attach yet.`, response.status, `GET ${path}`);
    }

    const disposition = response.headers.get("Content-Disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "resume.pdf";
    const bytes = new Uint8Array(await response.arrayBuffer());

    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    return { name, base64: btoa(binary) };
}

/**
 * The content script cannot post this itself — its origin is the career page,
 * which the API's CORS list does not include. Same boundary as the resume fetch.
 */
export function createCapture(page: CapturePayload): Promise<CaptureCreated> {
    return request<CaptureCreated>("/job-description", {
        method: "POST",
        body: JSON.stringify(page),
    });
}

/** A stored capture's status: `raw` until it has been read into a job (or discarded). */
export async function captureStatus(descriptionId: string): Promise<string> {
    return (await request<{ status: string }>(`/job-description/${descriptionId}`)).status;
}

export interface SuggestedAnswer {
    question: string;
    key: string | null;
    answer: string | null;
    reason: string;
}

/** The AI tier matches questions the word match missed to stored answers — one
 * embedding call and a short model call per question that has close candidates. */
export async function suggestAnswers(questions: string[]): Promise<SuggestedAnswer[]> {
    const reply = await request<{ suggestions: SuggestedAnswer[] }>(
        "/answers/suggest",
        { method: "POST", body: JSON.stringify({ questions }) },
        true,
        AI_URL,
    );
    return reply.suggestions;
}

/** The AI tier reads a stored capture into a job — one model call, 10–30 s. */
export function processCapture(descriptionId: string): Promise<CaptureProcessed> {
    return request<CaptureProcessed>(`/capture/${descriptionId}`, { method: "POST" }, true, AI_URL);
}
