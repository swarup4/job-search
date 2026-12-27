import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { InterviewPrep, PREP_STAGES } from "@/component/InterviewPrep";
import { ApiError, buildInterviewPrep, completeInterviewPrep, getInterviewPrep } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    buildInterviewPrep: vi.fn(),
    completeInterviewPrep: vi.fn(),
    getInterviewPrep: vi.fn(),
}));
vi.mock("@/hooks/useSteps", () => ({ useJobSteps: () => ({ steps: null }), activityOf: vi.fn() }));

const pack = {
    questionGroups: [
        {
            round: "screening",
            topic: "The company",
            questions: [{ question: "Why Acme?", answer: "Describe your interest.", example: "Lead at Initech: Led four" }],
        },
        { round: "technical", topic: "Docker", questions: [{ question: "What is a layer?", answer: "", example: "" }] },
    ],
    stories: [],
    gaps: [{ requirement: "Kubernetes", answer: "Docker today." }],
    research: [],
    modelName: "qwen",
    builtAt: "2026-12-27T00:00:00Z",
};

it("is offered from staged until the outcome is settled", () => {
    expect([...PREP_STAGES]).toEqual(["staged", "applied", "viewed", "screening", "interview", "offer"]);
});

it("shows each round's questions and answers under its own tab", async () => {
    getInterviewPrep.mockResolvedValue(pack);
    render(<InterviewPrep jobId="j1" />);

    expect(await screen.findByText("Why Acme?")).toBeInTheDocument();
    expect(screen.getByText("Describe your interest.")).toBeInTheDocument();
    expect(screen.getByText("Lead at Initech: Led four")).toBeInTheDocument();
    expect(screen.queryByText("What is a layer?")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: /Technical/ }));
    expect(screen.getByText("What is a layer?")).toBeInTheDocument();
    expect(screen.getByText(/No answer was kept/)).toBeInTheDocument();
    expect(screen.getByText("Docker today.")).toBeInTheDocument();
    expect(screen.queryByText("Why Acme?")).not.toBeInTheDocument();

    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /System design/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: "Prepare System design" })).toBeInTheDocument();
});

it("shows a published question's answer as markdown, under its source", async () => {
    const published = {
        question: "What is JSX?",
        answer: "A **syntax**. <img src=x onerror=alert(1)>",
        example: "",
        source: "acme/react, MIT",
        url: "https://github.com/acme/react",
    };
    getInterviewPrep.mockResolvedValue({
        ...pack,
        questionGroups: [{ round: "screening", topic: "React", questions: [published] }],
    });
    const { container } = render(<InterviewPrep jobId="j1" />);

    expect(await screen.findByRole("link", { name: "acme/react, MIT", hidden: true })).toHaveAttribute(
        "href",
        published.url
    );
    expect(container.querySelector("strong")).toHaveTextContent("syntax");
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(/copied from public lists and websites/)).toBeInTheDocument();
});

it("prepares only the open tab's round, and leaves the others to ask for", async () => {
    getInterviewPrep.mockRejectedValue(new ApiError("none", { status: 404 }));
    let finish;
    buildInterviewPrep.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    render(<InterviewPrep jobId="j2" />);

    await userEvent.click(await screen.findByRole("tab", { name: /Technical/ }));
    await userEvent.click(screen.getByRole("button", { name: "Prepare Technical" }));
    expect(buildInterviewPrep.mock.calls).toEqual([["j2", "technical"]]);

    // One local model: a second round waits for the first.
    await userEvent.click(screen.getByRole("tab", { name: /Behavioural/ }));
    expect(screen.getByRole("button", { name: /Wait for the running round/ })).toBeDisabled();

    finish({ ...pack, questionGroups: [pack.questionGroups[1]] });
    expect(await screen.findByRole("button", { name: "Prepare Behavioural" })).toBeEnabled();
    await userEvent.click(screen.getByRole("tab", { name: /Technical/ }));
    expect(screen.getByText("What is a layer?")).toBeInTheDocument();
});

it("asks for each round when the stored prep is from before the rounds", async () => {
    getInterviewPrep.mockResolvedValue({ ...pack, questionGroups: [] });
    render(<InterviewPrep jobId="j1" />);
    expect(await screen.findByRole("button", { name: "Prepare HR screening" })).toBeInTheDocument();
});

it("deletes the prep only after you confirm it is complete", async () => {
    getInterviewPrep.mockResolvedValue(pack);
    completeInterviewPrep.mockResolvedValue(undefined);
    render(<InterviewPrep jobId="j1" />);

    await userEvent.click(await screen.findByRole("button", { name: "Mark as complete" }));
    expect(completeInterviewPrep).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Complete and delete" }));
    expect(completeInterviewPrep).toHaveBeenCalledWith("j1");
    expect(await screen.findByRole("button", { name: "Prepare HR screening" })).toBeInTheDocument();
    expect(screen.queryByText("Why Acme?")).not.toBeInTheDocument();
});
