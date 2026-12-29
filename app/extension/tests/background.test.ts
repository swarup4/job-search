import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FrameResult } from "@/shared/messages";

import { deliver, fakeChrome } from "./support/chrome";
import {
    makeApplicant,
    makeApplication,
    makeJob,
    makeLogin,
    makeProfile,
} from "./support/fixtures";

const api = vi.hoisted(() => ({
    login: vi.fn(),
    getProfile: vi.fn(),
    getTailoredProfile: vi.fn(),
    getApplicant: vi.fn(),
    getAnswerBank: vi.fn(),
    saveAnswers: vi.fn(),
    listStaged: vi.fn(),
    getJob: vi.fn(),
    recordFill: vi.fn(),
    setStatus: vi.fn(),
    getResumePdf: vi.fn(),
    createCapture: vi.fn(),
    captureStatus: vi.fn(),
    processCapture: vi.fn(),
    suggestAnswers: vi.fn(),
}));

vi.mock("@/shared/api", () => api);

function frame(overrides: Partial<FrameResult> = {}): FrameResult {
    return {
        platform: "greenhouse",
        scanned: 2,
        filled: [],
        pending: [],
        answered: [],
        resumeAttached: false,
        resumeHint: null,
        blocked: null,
        ...overrides,
    };
}

const FILLED = { selector: "#email", label: "Email", value: "applicant@example.com", source: "profile" as const, highlighted: true };

type Reply = { ok: true; value: unknown } | { ok: false; error: string };

async function ask(message: unknown, sender: chrome.runtime.MessageSender = {}): Promise<Reply> {
    return (await deliver(message, sender)) as Reply;
}

function value<T>(reply: Reply): T {
    if (!reply.ok) throw new Error(`worker replied with error: ${reply.error}`);
    return reply.value as T;
}

/** Frame 0 answers the ping; every frame answers the request with `replies[frameId]`. */
function framesReply(replies: Record<number, unknown>): void {
    const chrome = fakeChrome();
    chrome.webNavigation.getAllFrames.mockResolvedValue(
        Object.keys(replies).map((id) => ({ frameId: Number(id) })),
    );
    chrome.tabs.sendMessage.mockImplementation(async (_tabId, message, options) => {
        if ((message as { type: string }).type === "ping") return { ok: true, value: null };
        const reply = replies[options?.frameId ?? 0];
        if (reply instanceof Error) throw reply;
        return reply;
    });
}

beforeEach(async () => {
    for (const fn of Object.values(api)) fn.mockReset();
    api.getProfile.mockResolvedValue(makeProfile());
    api.getApplicant.mockResolvedValue(makeApplicant());
    api.getAnswerBank.mockResolvedValue([]);
    api.listStaged.mockResolvedValue([]);
    api.getTailoredProfile.mockResolvedValue(null);
    api.getResumePdf.mockResolvedValue({ name: "resume.pdf", base64: "JVBERg==" });
    api.recordFill.mockResolvedValue({});
    api.suggestAnswers.mockResolvedValue([]);
    vi.resetModules();
    await import("@/background");
});

describe("message routing", () => {
    it("registers one runtime listener and one tab-removed listener", () => {
        expect(fakeChrome().runtime.onMessage.listeners).toHaveLength(1);
        expect(fakeChrome().tabs.onRemoved.listeners).toHaveLength(1);
    });

    it("rejects an unknown request", async () => {
        expect(await ask({ type: "nope" })).toEqual({ ok: false, error: "Unknown request: nope" });
    });

    it("turns a thrown handler error into an error reply", async () => {
        api.login.mockRejectedValueOnce(new Error("Wrong password"));
        expect(await ask({ type: "signIn", email: "a@example.com", password: "x" })).toEqual({ ok: false, error: "Wrong password" });
    });

    it("signIn returns the account", async () => {
        const login = makeLogin();
        api.login.mockResolvedValueOnce(login);
        expect(value(await ask({ type: "signIn", email: "applicant@example.com", password: "pw" }))).toEqual(login.account);
        expect(api.login).toHaveBeenCalledWith("applicant@example.com", "pw");
    });

    it("signOut clears the stored session", async () => {
        const { session, local } = fakeChrome().storage;
        session.data.set("accessToken", "access-1");
        local.data.set("session", { refreshToken: "r", account: makeLogin().account });
        await ask({ type: "signOut" });
        expect(session.data.has("accessToken")).toBe(false);
        expect(local.data.has("session")).toBe(false);
    });
});

describe("context", () => {
    it("reports signed-out without calling the API", async () => {
        fakeChrome().tabs.get.mockResolvedValue({ id: 5, url: "https://jobs.lever.co/examplecorp/1" });
        const context = value<{ account: unknown; platform: string; fillable: boolean }>(await ask({ type: "context", tabId: 5 }));
        expect(context).toMatchObject({ account: null, platform: "lever", fillable: true });
        expect(api.listStaged).not.toHaveBeenCalled();
    });

    it("matches the tab to a staged application and its job", async () => {
        fakeChrome().storage.local.data.set("session", { refreshToken: "r", account: makeLogin().account });
        const application = makeApplication();
        fakeChrome().tabs.get.mockResolvedValue({ id: 5, url: `${application.applyUrl}/apply` });
        api.listStaged.mockResolvedValue([application]);
        api.getJob.mockResolvedValue(makeJob());

        const context = value<{ application: { id: string } | null; job: { title: string } | null; staged: unknown[] }>(
            await ask({ type: "context", tabId: 5 }),
        );
        expect(context.application?.id).toBe("app-1");
        expect(context.job?.title).toBe("Platform Engineer");
        expect(context.staged).toHaveLength(1);
    });

    it("matches by the job's listing URL when no apply URL is stored", async () => {
        fakeChrome().storage.local.data.set("session", { refreshToken: "r", account: makeLogin().account });
        const listingUrl = "https://examplecorp.wd5.myworkdayjobs.com/careers/job/Remote/Engineer_R123";
        fakeChrome().tabs.get.mockResolvedValue({ id: 5, url: `${listingUrl}/apply/applyManually` });
        api.listStaged.mockResolvedValue([makeApplication({ applyUrl: null })]);
        api.getJob.mockResolvedValue(makeJob({ listingUrl }));

        const context = value<{ application: { id: string } | null }>(await ask({ type: "context", tabId: 5 }));
        expect(context.application?.id).toBe("app-1");
    });

    it("marks a chrome:// page as not fillable", async () => {
        fakeChrome().tabs.get.mockResolvedValue({ id: 5, url: "chrome://extensions" });
        expect(value<{ fillable: boolean }>(await ask({ type: "context", tabId: 5 })).fillable).toBe(false);
    });
});

function suggestMessages(): unknown[] {
    return fakeChrome()
        .tabs.sendMessage.mock.calls.map(([, message]) => message)
        .filter((message) => (message as { type: string }).type === "suggest");
}

describe("answer suggestions after a fill (P15-01)", () => {
    const WHY = { selector: "#why", question: "Why us?", kind: "textarea" as const, options: [] };
    const NOTICE = { selector: "#join", question: "How soon can you join?", kind: "text" as const, options: [] };

    it("asks once per question and sends the matched ones to the page by selector", async () => {
        api.suggestAnswers.mockResolvedValue([
            { question: "Why us?", key: null, answer: null, reason: "no stored answer fits" },
            { question: "How soon can you join?", key: "notice_period", answer: "30 days", reason: "same" },
        ]);
        framesReply({ 0: { ok: true, value: frame({ pending: [WHY, NOTICE, { ...NOTICE, selector: "#join2" }] }) } });

        await ask({ type: "fillTab", tabId: 3, applicationId: null });

        await vi.waitFor(() => expect(suggestMessages()).toHaveLength(1));
        expect(api.suggestAnswers).toHaveBeenCalledWith(["Why us?", "How soon can you join?"]);
        expect(suggestMessages()[0]).toEqual({
            type: "suggest",
            suggestions: [
                { selector: "#join", key: "notice_period", answer: "30 days" },
                { selector: "#join2", key: "notice_period", answer: "30 days" },
            ],
            error: null,
        });
    });

    it("does not ask when nothing is pending", async () => {
        framesReply({ 0: { ok: true, value: frame({ filled: [FILLED] }) } });
        await ask({ type: "fillTab", tabId: 3, applicationId: null });
        expect(api.suggestAnswers).not.toHaveBeenCalled();
    });

    it("tells the page why there are none when the AI tier fails", async () => {
        api.suggestAnswers.mockRejectedValue(new Error("Cannot reach the AI tier"));
        vi.spyOn(console, "error").mockImplementation(() => undefined);
        framesReply({ 0: { ok: true, value: frame({ pending: [WHY] }) } });

        const reply = await ask({ type: "fillTab", tabId: 3, applicationId: null });

        expect(reply.ok).toBe(true);
        await vi.waitFor(() =>
            expect(suggestMessages()).toEqual([
                { type: "suggest", suggestions: [], error: "Cannot reach the AI tier" },
            ]),
        );
    });
});

describe("fillTab", () => {
    it("injects when the ping fails, then fans out to every frame", async () => {
        const chrome = fakeChrome();
        chrome.webNavigation.getAllFrames.mockResolvedValue([{ frameId: 0 }]);
        chrome.tabs.sendMessage
            .mockRejectedValueOnce(new Error("no receiver"))
            .mockResolvedValueOnce({ ok: true, value: frame({ filled: [FILLED] }) });

        await ask({ type: "fillTab", tabId: 3, applicationId: null });
        expect(chrome.scripting.executeScript).toHaveBeenCalledWith({
            target: { tabId: 3, allFrames: true },
            files: ["content.js"],
        });
    });

    it("merges frames, records against the application, badges and stores tab state", async () => {
        framesReply({
            0: { ok: true, value: frame({ platform: "other", scanned: 0 }) },
            7: {
                ok: true,
                value: frame({
                    filled: [FILLED],
                    pending: [{ selector: "#why", question: "Why us?", kind: "textarea", options: [] }],
                    resumeAttached: true,
                }),
            },
            9: new Error("frame gone"),
        });

        const result = value<FrameResult>(await ask({ type: "fillTab", tabId: 3, applicationId: "app-1" }));
        expect(result).toMatchObject({ platform: "greenhouse", scanned: 2, resumeAttached: true, blocked: null });
        expect(result.filled).toEqual([FILLED]);

        const pendingAnswer = { selector: "#why", question: "Why us?", answer: null, answeredByUser: false };
        expect(api.recordFill).toHaveBeenCalledWith("app-1", [FILLED], [pendingAnswer]);
        expect(fakeChrome().action.setBadgeText).toHaveBeenCalledWith({ tabId: 3, text: "1" });
        expect(fakeChrome().storage.session.data.get("fill:3")).toEqual({
            applicationId: "app-1",
            filled: [FILLED],
            answered: [pendingAnswer],
        });
    });

    it("hands the content script data but never the token", async () => {
        fakeChrome().storage.session.data.set("accessToken", "secret-access-token");
        framesReply({ 0: { ok: true, value: frame() } });
        await ask({ type: "fillTab", tabId: 3, applicationId: null });

        const fillCall = fakeChrome().tabs.sendMessage.mock.calls.find(
            ([, message]) => (message as { type: string }).type === "fill",
        );
        expect(fillCall).toBeDefined();
        expect(JSON.stringify(fillCall?.[1])).not.toContain("secret-access-token");
        expect(JSON.stringify(fillCall?.[1])).not.toMatch(/refreshToken|accessToken/);
    });

    it("does not record when the tab matches nothing staged", async () => {
        framesReply({ 0: { ok: true, value: frame({ filled: [FILLED] }) } });
        await ask({ type: "fillTab", tabId: 3, applicationId: null });
        expect(api.recordFill).not.toHaveBeenCalled();
    });

    it("sends the tailored resume for a staged application and the base one otherwise", async () => {
        api.listStaged.mockResolvedValue([makeApplication()]);
        framesReply({ 0: { ok: true, value: frame() } });
        await ask({ type: "fillTab", tabId: 3, applicationId: "app-1" });
        expect(api.getResumePdf).toHaveBeenLastCalledWith("job-1");
        await ask({ type: "fillTab", tabId: 3, applicationId: null });
        expect(api.getResumePdf).toHaveBeenLastCalledWith(null);
    });

    it("fills a staged application from its tailored entries, and any other page from the profile", async () => {
        const skill = [
            { id: "s1", name: "Cloud", items: ["AWS"] },
            { id: "s2", name: "Languages", items: ["Python"] },
        ];
        const own = makeProfile({ skill });
        const work = [{ ...own.work[0]!, bullets: ["Ran Kubernetes"] }];
        const cloud = { ...skill[0]!, items: ["AWS", "Kubernetes"] };
        api.getProfile.mockResolvedValue(own);
        api.listStaged.mockResolvedValue([makeApplication()]);
        api.getTailoredProfile.mockResolvedValue({ work, skill: [cloud] });
        framesReply({ 0: { ok: true, value: frame() } });
        const sent = () =>
            fakeChrome().tabs.sendMessage.mock.calls.filter(
                ([, message]) => (message as { type: string }).type === "fill",
            ).at(-1)?.[1];

        await ask({ type: "fillTab", tabId: 3, applicationId: "app-1" });
        expect(api.getTailoredProfile).toHaveBeenCalledWith("r1");
        expect(sent()).toMatchObject({ data: { profile: { name: own.name, work, skill: [cloud, skill[1]] } } });

        await ask({ type: "fillTab", tabId: 3, applicationId: null });
        expect(api.getTailoredProfile).toHaveBeenCalledTimes(1);
        expect(sent()).toMatchObject({ data: { profile: own } });
    });

    it("attaches nothing, never the base resume, when the tailored one fails", async () => {
        vi.spyOn(console, "error").mockImplementation(() => undefined);
        api.listStaged.mockResolvedValue([makeApplication()]);
        api.getResumePdf.mockRejectedValue(new Error("503"));
        framesReply({ 0: { ok: true, value: frame() } });
        await ask({ type: "fillTab", tabId: 3, applicationId: "app-1" });

        expect(api.getResumePdf.mock.calls).toEqual([["job-1"]]);
        const fill = fakeChrome().tabs.sendMessage.mock.calls.find(
            ([, message]) => (message as { type: string }).type === "fill",
        );
        expect(fill?.[1]).toMatchObject({ data: { resume: null, tracked: true } });
    });

    it("still fills without a base resume", async () => {
        api.getResumePdf.mockRejectedValueOnce(new Error("none"));
        framesReply({ 0: { ok: true, value: frame({ filled: [FILLED] }) } });
        expect((await ask({ type: "fillTab", tabId: 3, applicationId: null })).ok).toBe(true);
    });

    it.each([
        ["a frame crashed", { 0: { ok: false, error: "boom" } }, /The fill failed: boom/],
        ["no frame answered", { 0: undefined }, /did not respond/],
        ["nothing was scanned", { 0: { ok: true, value: frame({ scanned: 0 }) } }, /No form fields found/],
        ["the adapter said why", { 0: { ok: true, value: frame({ blocked: "Click Easy Apply first, then fill." }) } }, /Easy Apply/],
    ])("explains an empty result when %s", async (_name, replies, reason) => {
        framesReply(replies);
        const result = value<FrameResult>(await ask({ type: "fillTab", tabId: 3, applicationId: null }));
        expect(result.blocked).toMatch(reason);
    });
});

describe("answers and submission", () => {
    const sender = { tab: { id: 4 } } as chrome.runtime.MessageSender;

    it("recordAnswers from the panel uses the sender tab's application", async () => {
        fakeChrome().storage.session.data.set("fill:4", { applicationId: "app-1", filled: [], answered: [] });
        const answered = [{ question: "Q", answer: "A", answeredByUser: true }];
        await ask({ type: "recordAnswers", answered }, sender);
        expect(api.recordFill).toHaveBeenCalledWith("app-1", [], answered);
    });

    it.each([
        { type: "signIn", email: "a@example.com", password: "pw" },
        { type: "confirmSubmitted", applicationId: "app-1" },
        { type: "fillTab", tabId: 4, applicationId: null },
    ])("refuses $type from a page's content script", async (request) => {
        const reply = await ask(request, sender);
        expect(reply).toEqual({ ok: false, error: `Not allowed from here: ${request.type}` });
        expect(api.login).not.toHaveBeenCalled();
        expect(api.setStatus).not.toHaveBeenCalled();
    });

    it("recordAnswers keeps two fields that ask the same question apart", async () => {
        const first = { selector: "#start-1", question: "Start date", answer: null, answeredByUser: false };
        const second = { selector: "#start-2", question: "Start date", answer: null, answeredByUser: false };
        fakeChrome().storage.session.data.set("fill:4", { applicationId: "app-1", filled: [], answered: [first, second] });

        const typed = { ...second, answer: "June", answeredByUser: true };
        await ask({ type: "recordAnswers", answered: [typed] }, sender);

        expect(api.recordFill).toHaveBeenCalledWith("app-1", [], [first, typed]);
    });

    it("recordAnswers is a no-op for an untracked tab", async () => {
        await ask({ type: "recordAnswers", answered: [] }, sender);
        expect(api.recordFill).not.toHaveBeenCalled();
        expect(api.saveAnswers).not.toHaveBeenCalled();
    });

    it("recordAnswers keeps the user's own answers in the bank, tracked or not", async () => {
        const answered = [
            { question: "Why us?", answer: "Mission", answeredByUser: true },
            { question: "Visa?", answer: null, answeredByUser: false },
        ];
        await ask({ type: "recordAnswers", answered }, sender);
        expect(api.saveAnswers).toHaveBeenCalledWith([{ question: "Why us?", answer: "Mission" }]);
        expect(api.recordFill).not.toHaveBeenCalled();
    });

    it("confirmSubmitted marks applied with confirmedByUser (NFR-7)", async () => {
        api.setStatus.mockResolvedValueOnce({});
        await ask({ type: "confirmSubmitted", applicationId: "app-1" });
        expect(api.setStatus).toHaveBeenCalledWith("app-1", "applied", "Submitted from the extension", true);
    });

    it("confirmTabSubmitted resolves the application from the sender tab, and only if tracked", async () => {
        await ask({ type: "confirmTabSubmitted" }, sender);
        expect(api.setStatus).not.toHaveBeenCalled();

        fakeChrome().storage.session.data.set("fill:4", { applicationId: "app-1", filled: [], answered: [] });
        api.setStatus.mockResolvedValueOnce({});
        await ask({ type: "confirmTabSubmitted" }, sender);
        expect(api.setStatus).toHaveBeenCalledWith("app-1", "applied", "Submitted from the extension", true);
    });

    it("clearHighlights broadcasts clear and resets the badge", async () => {
        framesReply({ 0: { ok: true, value: null } });
        await ask({ type: "clearHighlights", tabId: 4 });
        expect(fakeChrome().tabs.sendMessage).toHaveBeenCalledWith(4, { type: "clear" }, { frameId: 0 });
        expect(fakeChrome().action.setBadgeText).toHaveBeenCalledWith({ tabId: 4, text: "" });
    });

    it("forgets a tab's state when it closes", () => {
        fakeChrome().storage.session.data.set("fill:4", { applicationId: "app-1", filled: [], answered: [] });
        fakeChrome().tabs.onRemoved.listeners[0]?.(4);
        expect(fakeChrome().storage.session.data.has("fill:4")).toBe(false);
    });
});

describe("captureTab", () => {
    const page = {
        url: "https://careers.example.com/jobs/1",
        pageTitle: "Engineer",
        markdown: "# Engineer",
        region: "main",
        textLength: 8,
        links: ["https://careers.example.com/apply"],
    };

    function captureReplies(reply: unknown): void {
        fakeChrome().tabs.sendMessage.mockImplementation(async (_tab, message) =>
            (message as { type: string }).type === "ping" ? { ok: true, value: null } : reply,
        );
    }

    it("stores the page then has the AI tier read it", async () => {
        captureReplies({ ok: true, value: page });
        api.createCapture.mockResolvedValueOnce({ id: "d1", duplicate: false });
        api.processCapture.mockResolvedValueOnce({ parsed: true, title: "Engineer" });

        const outcome = value<Record<string, unknown>>(await ask({ type: "captureTab", tabId: 2 }));
        expect(api.createCapture).toHaveBeenCalledWith(page);
        expect(outcome).toMatchObject({ id: "d1", duplicate: false, characters: 10, links: 1, processed: { parsed: true } });
    });

    it("does not re-read an unchanged page that was already read", async () => {
        captureReplies({ ok: true, value: page });
        api.createCapture.mockResolvedValueOnce({ id: "d1", duplicate: true });
        api.captureStatus.mockResolvedValueOnce("processed");
        await ask({ type: "captureTab", tabId: 2 });
        expect(api.processCapture).not.toHaveBeenCalled();
    });

    it("keeps the stored capture and reports a failed read", async () => {
        captureReplies({ ok: true, value: page });
        api.createCapture.mockResolvedValueOnce({ id: "d1", duplicate: false });
        api.processCapture.mockRejectedValueOnce(new Error("model offline"));
        expect(value<{ processError: string }>(await ask({ type: "captureTab", tabId: 2 })).processError).toBe("model offline");
    });

    it("errors when the page has nothing to capture", async () => {
        captureReplies({ ok: true, value: null });
        expect(await ask({ type: "captureTab", tabId: 2 })).toEqual({ ok: false, error: "Found nothing to capture on this page." });
    });
});
