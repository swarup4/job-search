import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { JobList, toListItem } from "@/component/JobList";

vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const item = (overrides) => ({
    id: "j1",
    role: "Platform Engineer",
    company: "Example Corp",
    location: "Springfield",
    posted: "2h ago",
    source: "LinkedIn",
    type: "Full time",
    mode: "Remote",
    salary: null,
    match: 72,
    scored: true,
    risks: 0,
    present: 5,
    missing: 3,
    gate: null,
    reason: null,
    shortlisted: false,
    ...overrides,
});

describe("JobList list view", () => {
    it("renders a row per job with the job and Review links", () => {
        render(<JobList jobs={[item(), item({ id: "j2", role: "Data Engineer" })]} from="search" />);
        expect(screen.getByRole("link", { name: "Platform Engineer" })).toHaveAttribute("href", "/jobs/j1?from=search");
        const reviews = screen.getAllByRole("link", { name: "Review" });
        expect(reviews).toHaveLength(2);
        expect(reviews[0]).toHaveAttribute("href", "/jobs/j1/keywords?from=search");
        expect(screen.getAllByText("no risk flags")).toHaveLength(2);
    });

    it("counts risk flags", () => {
        render(<JobList jobs={[item({ risks: 1 }), item({ id: "j2", risks: 3 })]} />);
        expect(screen.getByText("1 risk flag")).toBeInTheDocument();
        expect(screen.getByText("3 risk flags")).toBeInTheDocument();
    });

    it("offers no Review for an unscored job, which has nothing to review", () => {
        const { container } = render(<JobList jobs={[item({ scored: false })]} />);
        expect(screen.queryByRole("link", { name: "Review" })).toBeNull();
        expect(screen.getByText("not scored yet")).toBeInTheDocument();
        expect(container.querySelector(".match-score")).toBeNull();
    });

    it("shows a gated job as set aside, with its reason and no Review", () => {
        render(<JobList jobs={[item({ gate: "seniority", reason: "Needs 15 years" })]} />);
        expect(screen.getByText("Set aside")).toBeInTheDocument();
        expect(screen.getByText("Needs 15 years")).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Review" })).toBeNull();
    });

    it("shows the salary when known", () => {
        render(<JobList jobs={[item({ salary: "$100k" })]} />);
        expect(screen.getByText("$100k")).toBeInTheDocument();
    });

    it("saves a bookmark through onShortlist with the job", async () => {
        const onShortlist = vi.fn().mockResolvedValue(undefined);
        const job = item();
        render(<JobList jobs={[job]} onShortlist={onShortlist} />);
        await userEvent.click(screen.getByRole("button", { name: "Add to shortlist" }));
        await waitFor(() => expect(onShortlist).toHaveBeenCalledWith(job, true));
    });
});

describe("JobList grid view", () => {
    it("shows keyword counts and a Review link", () => {
        render(<JobList view="grid" jobs={[item()]} from="shortlist" />);
        expect(screen.getByText("5 present · 3 missing")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Review" })).toHaveAttribute("href", "/jobs/j1/keywords?from=shortlist");
        expect(screen.getByText("Full time")).toBeInTheDocument();
    });

    it("explains an unscored and a gated job", () => {
        render(<JobList view="grid" jobs={[item({ scored: false }), item({ id: "j2", gate: "x" })]} />);
        expect(screen.getByText("not scored yet")).toBeInTheDocument();
        expect(screen.getByText("not compared with your resume")).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Review" })).toBeNull();
    });
});

describe("toListItem", () => {
    const NOW = new Date("2026-03-01T12:00:00Z");
    beforeEach(() => {
        vi.useFakeTimers({ toFake: ["Date"] });
        vi.setSystemTime(NOW);
    });
    afterEach(() => vi.useRealTimers());

    const job = {
        id: "j1",
        title: "Platform Engineer",
        company: "Example Corp",
        location: "Springfield",
        postedAt: new Date(NOW.getTime() - 3 * 86400_000).toISOString(),
        discoveredAt: new Date(NOW.getTime() - 3600_000).toISOString(),
        source: "career_page",
        jobType: "full_time",
        workMode: "hybrid",
        salaryText: "$100k",
        deadlineAt: null,
    };

    it("reshapes an API job with its match summary", () => {
        const summary = { score: 81, riskCount: 2, presentCount: 6, missingCount: 1, gate: null, risk: null };
        expect(toListItem(job, summary, { shortlisted: true })).toEqual({
            id: "j1",
            role: "Platform Engineer",
            company: "Example Corp",
            location: "Springfield",
            posted: "3d ago",
            source: "Career page",
            type: "Full-time",
            mode: "Hybrid",
            salary: "$100k",
            match: 81,
            scored: true,
            risks: 2,
            present: 6,
            missing: 1,
            gate: null,
            reason: null,
            deadlineAt: null,
            expiredAt: null,
            shortlisted: true,
        });
    });

    it("marks a job with no summary as unscored", () => {
        expect(toListItem(job, null)).toMatchObject({ match: 0, scored: false, risks: 0, shortlisted: false });
    });

    it("falls back to discovery time, then 'recently'", () => {
        expect(toListItem({ ...job, postedAt: null }, null).posted).toBe("1h ago");
        expect(toListItem({ ...job, postedAt: null, discoveredAt: null }, null).posted).toBe("recently");
    });

    it("keeps an unknown source as it is and leaves unknown types empty", () => {
        expect(toListItem({ ...job, source: "other_board", jobType: "x", workMode: null }, null)).toMatchObject({
            source: "other_board",
            type: null,
            mode: null,
        });
    });

    it("carries a gated summary's reason", () => {
        expect(toListItem(job, { score: 0, gate: "seniority", risk: "Too senior" })).toMatchObject({
            gate: "seniority",
            reason: "Too senior",
            scored: true,
        });
    });

    it("renders as a row with its source label", () => {
        render(<JobList jobs={[toListItem(job, { score: 81 })]} />);
        expect(screen.getByRole("link", { name: "Platform Engineer" })).toBeInTheDocument();
        expect(screen.getByText("Career page")).toBeInTheDocument();
    });
});
