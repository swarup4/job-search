import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "@/popup/App";
import { Capture } from "@/popup/Capture";
import { Review } from "@/popup/Review";
import { SignIn } from "@/popup/SignIn";
import type { CaptureOutcome, FrameResult, TabContext, WorkerRequest } from "@/shared/messages";

import { fakeChrome } from "../support/chrome";
import { makeApplication, makeJob, makeLogin } from "../support/fixtures";

type Handler = (request: WorkerRequest) => unknown;

/** Routes popup → worker messages by type; an unrouted type fails loudly. */
function worker(routes: Partial<Record<WorkerRequest["type"], Handler>>): void {
    fakeChrome().runtime.sendMessage.mockImplementation(async (message) => {
        const request = message as WorkerRequest;
        const route = routes[request.type];
        if (!route) return { ok: false, error: `unrouted ${request.type}` };
        try {
            return { ok: true, value: await route(request) };
        } catch (cause) {
            return { ok: false, error: cause instanceof Error ? cause.message : String(cause) };
        }
    });
}

function sent(type: WorkerRequest["type"]): WorkerRequest[] {
    return fakeChrome()
        .runtime.sendMessage.mock.calls.map(([message]) => message as WorkerRequest)
        .filter((message) => message.type === type);
}

function frame(overrides: Partial<FrameResult> = {}): FrameResult {
    return {
        platform: "greenhouse",
        scanned: 4,
        filled: [],
        pending: [],
        answered: [],
        resumeAttached: false,
        resumeHint: null,
        blocked: null,
        ...overrides,
    };
}

const SIGNED_OUT: TabContext = {
    account: null,
    application: null,
    job: null,
    staged: [],
    platform: "greenhouse",
    fillable: true,
};

const application = makeApplication();
const SIGNED_IN: TabContext = {
    account: makeLogin().account,
    application,
    job: makeJob(),
    staged: [{ application, job: makeJob() }],
    platform: "greenhouse",
    fillable: true,
};

beforeEach(() => {
    fakeChrome().tabs.query.mockResolvedValue([{ id: 7 }]);
});

describe("App", () => {
    it("asks the worker for the active tab's context", async () => {
        worker({ context: () => SIGNED_OUT });
        render(<App />);
        expect(screen.getByText("Loading…")).toBeInTheDocument();
        await screen.findByText("Sign in with your JobPilot account.");
        expect(sent("context")).toEqual([{ type: "context", tabId: 7 }]);
    });

    it("signs in and reloads the context", async () => {
        let signedIn = false;
        worker({
            context: () => (signedIn ? SIGNED_IN : SIGNED_OUT),
            signIn: () => {
                signedIn = true;
                return makeLogin().account;
            },
        });
        const user = userEvent.setup();
        render(<App />);

        await user.type(await screen.findByPlaceholderText("you@example.com"), "applicant@example.com");
        await user.type(screen.getByPlaceholderText("Password"), "pw");
        await user.click(screen.getByRole("button", { name: "Sign in" }));

        await screen.findByText("Platform Engineer");
        expect(sent("signIn")).toEqual([{ type: "signIn", email: "applicant@example.com", password: "pw" }]);
        expect(screen.getByText("Test Applicant · sign out")).toBeInTheDocument();
    });

    it("shows the matched job and fills against its application, closing for the in-page panel", async () => {
        const close = vi.spyOn(window, "close").mockImplementation(() => undefined);
        worker({
            context: () => SIGNED_IN,
            fillTab: () => frame({ filled: [{ selector: "#e", label: "Email", value: "x", source: "profile", highlighted: true }] }),
        });
        const user = userEvent.setup();
        render(<App />);

        expect(await screen.findByText("Greenhouse")).toBeInTheDocument();
        expect(screen.getByText("Example Corp · Remote")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Fill this form" }));

        await waitFor(() => expect(close).toHaveBeenCalled());
        expect(sent("fillTab")).toEqual([{ type: "fillTab", tabId: 7, applicationId: "app-1" }]);
    });

    it("fills untracked when the user picks 'Not tracking this one'", async () => {
        vi.spyOn(window, "close").mockImplementation(() => undefined);
        worker({ context: () => SIGNED_IN, fillTab: () => frame() });
        const user = userEvent.setup();
        render(<App />);

        await user.selectOptions(await screen.findByRole("combobox"), "");
        await user.click(screen.getByRole("button", { name: "Fill this form" }));
        await waitFor(() => expect(sent("fillTab")).toEqual([{ type: "fillTab", tabId: 7, applicationId: null }]));
    });

    it("shows why nothing was filled", async () => {
        worker({ context: () => SIGNED_IN, fillTab: () => frame({ scanned: 0, blocked: "No form fields found on this step." }) });
        const user = userEvent.setup();
        render(<App />);
        await user.click(await screen.findByRole("button", { name: "Fill this form" }));
        expect(await screen.findByText("No form fields found on this step.")).toBeInTheDocument();
    });

    it("shows a worker error", async () => {
        worker({ context: () => SIGNED_IN, fillTab: () => { throw new Error("Sign in again."); } });
        const user = userEvent.setup();
        render(<App />);
        await user.click(await screen.findByRole("button", { name: "Fill this form" }));
        expect(await screen.findByText("Sign in again.")).toBeInTheDocument();
    });

    it("tells the user to open an application page on a non-fillable tab", async () => {
        worker({ context: () => ({ ...SIGNED_IN, fillable: false }) });
        render(<App />);
        expect(await screen.findByText("Open a job application page to fill it.")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Fill this form" })).toBeNull();
    });
});

describe("SignIn", () => {
    it("submits the credentials to the worker and reports the account", async () => {
        const account = makeLogin().account;
        worker({ signIn: () => account });
        const onSignedIn = vi.fn();
        const user = userEvent.setup();
        render(<SignIn onSignedIn={onSignedIn} />);

        await user.type(screen.getByPlaceholderText("you@example.com"), "applicant@example.com");
        await user.type(screen.getByPlaceholderText("Password"), "pw");
        await user.click(screen.getByRole("button", { name: "Sign in" }));

        await waitFor(() => expect(onSignedIn).toHaveBeenCalledWith(account));
    });

    it("shows the error from a failed sign-in", async () => {
        worker({ signIn: () => { throw new Error("Wrong email or password."); } });
        const onSignedIn = vi.fn();
        const user = userEvent.setup();
        render(<SignIn onSignedIn={onSignedIn} />);

        await user.type(screen.getByPlaceholderText("you@example.com"), "applicant@example.com");
        await user.type(screen.getByPlaceholderText("Password"), "bad");
        await user.click(screen.getByRole("button", { name: "Sign in" }));

        expect(await screen.findByText("Wrong email or password.")).toBeInTheDocument();
        expect(onSignedIn).not.toHaveBeenCalled();
    });
});

describe("Review", () => {
    const callbacks = () => ({ onShowPanel: vi.fn(), onClear: vi.fn(), onSubmitted: vi.fn() });

    it("shows what was filled, what needs the user, and the resume state", async () => {
        const handlers = callbacks();
        const user = userEvent.setup();
        render(
            <Review
                result={frame({
                    filled: [
                        { selector: "#a", label: "Email", value: "x", source: "profile", highlighted: true },
                        { selector: "#b", label: "Phone", value: "y", source: "profile", highlighted: true },
                    ],
                    pending: [{ selector: "#c", question: "Why us?", kind: "textarea", options: [] }],
                    resumeHint: "Attach resume.pdf yourself.",
                })}
                busy={false}
                tracked
                {...handlers}
            />,
        );

        expect(screen.getByText("2 filled")).toBeInTheDocument();
        expect(screen.getByText("1 need you")).toBeInTheDocument();
        expect(screen.getByText("no resume")).toBeInTheDocument();
        expect(screen.getByText("Attach resume.pdf yourself.")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Show the panel" }));
        await user.click(screen.getByRole("button", { name: "I submitted this" }));
        await user.click(screen.getByRole("button", { name: "Clear highlights" }));
        expect(handlers.onShowPanel).toHaveBeenCalledTimes(1);
        expect(handlers.onSubmitted).toHaveBeenCalledTimes(1);
        expect(handlers.onClear).toHaveBeenCalledTimes(1);
    });

    it("says every field was already answered", () => {
        render(<Review result={frame({ scanned: 3 })} busy={false} tracked {...callbacks()} />);
        expect(screen.getByText(/Found 3 fields, all already answered/)).toBeInTheDocument();
    });

    it("offers no submit confirmation when untracked", () => {
        render(<Review result={frame({ resumeAttached: true })} busy={false} tracked={false} {...callbacks()} />);
        expect(screen.queryByRole("button", { name: "I submitted this" })).toBeNull();
        expect(screen.getByText(/matches nothing staged/)).toBeInTheDocument();
        expect(screen.getByText("resume attached")).toBeInTheDocument();
    });

    it("disables its actions while busy", () => {
        render(<Review result={frame()} busy tracked {...callbacks()} />);
        expect(screen.getByRole("button", { name: "Clear highlights" })).toBeDisabled();
        expect(screen.getByRole("button", { name: "I submitted this" })).toBeDisabled();
    });
});

describe("Capture", () => {
    function outcome(overrides: Partial<CaptureOutcome> = {}): CaptureOutcome {
        return { id: "d1", duplicate: false, pageTitle: "Engineer", region: "main", characters: 4200, links: 3, ...overrides };
    }

    it("captures the tab and shows the job it became", async () => {
        worker({
            captureTab: () =>
                outcome({
                    processed: { parsed: true, jobId: "j1", duplicate: false, title: "Engineer", company: "Example Corp", technologies: 1, reason: null },
                }),
        });
        const user = userEvent.setup();
        render(<Capture tabId={7} />);

        await user.click(screen.getByRole("button", { name: "Capture this page" }));
        expect(await screen.findByText(/1 technology/)).toBeInTheDocument();
        expect(screen.getByText("Engineer")).toBeInTheDocument();
        expect(sent("captureTab")).toEqual([{ type: "captureTab", tabId: 7 }]);
        expect(screen.getByRole("button", { name: "Capture again" })).toBeInTheDocument();
    });

    it("reports an unchanged page", async () => {
        worker({ captureTab: () => outcome({ duplicate: true }) });
        const user = userEvent.setup();
        render(<Capture tabId={7} />);
        await user.click(screen.getByRole("button", { name: "Capture this page" }));
        expect(await screen.findByText(/Already captured/)).toBeInTheDocument();
    });

    it("reports a stored page that is not a job posting", async () => {
        worker({
            captureTab: () =>
                outcome({
                    region: "body",
                    processed: { parsed: false, jobId: null, duplicate: false, title: null, company: null, technologies: 0, reason: "a landing page" },
                }),
        });
        const user = userEvent.setup();
        render(<Capture tabId={7} />);
        await user.click(screen.getByRole("button", { name: "Capture this page" }));
        expect(await screen.findByText("Not a job posting — a landing page.")).toBeInTheDocument();
        expect(screen.getByText(/the whole page — no main region found/)).toBeInTheDocument();
    });

    it("shows a read failure and a capture failure", async () => {
        worker({ captureTab: () => outcome({ processError: "model offline" }) });
        const user = userEvent.setup();
        const { unmount } = render(<Capture tabId={7} />);
        await user.click(screen.getByRole("button", { name: "Capture this page" }));
        expect(await screen.findByText("Could not read it into a job: model offline")).toBeInTheDocument();
        unmount();

        worker({ captureTab: () => { throw new Error("This page did not respond."); } });
        render(<Capture tabId={7} />);
        await user.click(screen.getByRole("button", { name: "Capture this page" }));
        expect(await screen.findByText("This page did not respond.")).toBeInTheDocument();
    });
});
