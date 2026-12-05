import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { JobCard } from "@/component/JobCard";
import { PipelineColumn } from "@/component/PipelineColumn";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

const card = (overrides) => ({
    id: "j1",
    company: "Example Corp",
    role: "Platform Engineer",
    match: 72,
    scored: true,
    gate: null,
    location: "Springfield",
    since: "2h ago · LinkedIn",
    flag: null,
    file: null,
    ...overrides,
});

describe("JobCard", () => {
    it("links the whole card to the job, keeping the board as its section", () => {
        render(<JobCard card={card()} />);
        expect(screen.getByRole("link")).toHaveAttribute("href", "/jobs/j1?from=board");
        expect(screen.getByRole("heading", { name: "Platform Engineer" })).toBeInTheDocument();
        expect(screen.getByText("Example Corp")).toBeInTheDocument();
    });

    it("uses the given section in the link", () => {
        render(<JobCard card={card()} from="search" />);
        expect(screen.getByRole("link")).toHaveAttribute("href", "/jobs/j1?from=search");
    });

    it("shows the score ring when scored", () => {
        const { container } = render(<JobCard card={card()} />);
        expect(container.querySelector(".match-score")).toHaveTextContent("72");
    });

    it("shows no ring for an unscored job", () => {
        const { container } = render(<JobCard card={card({ scored: false, match: 0 })} />);
        expect(container.querySelector(".match-score")).toBeNull();
    });

    it("shows Set aside instead of a score for a gated job", () => {
        const { container } = render(<JobCard card={card({ gate: "seniority" })} />);
        expect(screen.getByText("Set aside")).toBeInTheDocument();
        expect(container.querySelector(".match-score")).toBeNull();
    });

    it("shows the location and the time on their own lines", () => {
        render(<JobCard card={card()} />);
        expect(screen.getByText("Springfield")).toBeInTheDocument();
        expect(screen.getByText("2h ago · LinkedIn")).toBeInTheDocument();
    });

    it("puts no pin by the time when there is no location", () => {
        const { container } = render(<JobCard card={card({ location: null, since: "Interview · 3d ago" })} />);
        expect(screen.getByText("Interview · 3d ago")).toBeInTheDocument();
        expect(container.querySelector(".lucide-map-pin")).toBeNull();
    });

    it("shows the flag, the deadline and the tailored file", () => {
        render(
            <JobCard
                card={card({
                    flag: { kind: "attention", text: "Keywords await you" },
                    deadlineAt: "2099-12-15T00:00:00Z",
                    file: "v3.tex",
                })}
            />
        );
        expect(screen.getByText("Keywords await you")).toBeInTheDocument();
        expect(screen.getByText(/^Apply by/)).toBeInTheDocument();
        expect(screen.getByText("v3.tex")).toBeInTheDocument();
    });

    it("shows expired instead of the deadline once the posting is gone", () => {
        render(<JobCard card={card({ deadlineAt: "2099-12-15T00:00:00Z", expiredAt: "2026-01-01T00:00:00Z" })} />);
        expect(screen.getByText("No longer listed")).toBeInTheDocument();
        expect(screen.queryByText(/Apply by/)).toBeNull();
    });
});

describe("PipelineColumn", () => {
    it("renders the label, real count and cards", () => {
        render(<PipelineColumn label="New" empty="Nothing yet." count={2} cards={[card(), card({ id: "j2", role: "Data Engineer" })]} onMore={vi.fn()} />);
        expect(screen.getByRole("heading", { name: "New" })).toBeInTheDocument();
        expect(screen.getByText("2")).toBeInTheDocument();
        expect(screen.getAllByRole("link")).toHaveLength(2);
        expect(screen.queryByRole("button")).toBeNull();
    });

    it("shows the empty message with no cards", () => {
        render(<PipelineColumn label="Applied" empty="Jobs you have applied to." count={0} cards={[]} onMore={vi.fn()} />);
        expect(screen.getByText("Jobs you have applied to.")).toBeInTheDocument();
    });

    it("offers the rest and asks for more", async () => {
        const onMore = vi.fn();
        render(<PipelineColumn label="New" empty="" count={7} cards={[card()]} onMore={onMore} />);
        await userEvent.click(screen.getByRole("button", { name: "Show more (6 left)" }));
        expect(onMore).toHaveBeenCalledTimes(1);
    });

    it("disables the button while loading and shows a column error", () => {
        render(<PipelineColumn label="New" empty="" count={7} cards={[card()]} loadingMore error="Timed out" onMore={vi.fn()} />);
        expect(screen.getByRole("button", { name: "Loading…" })).toBeDisabled();
        expect(screen.getByText("Timed out")).toBeInTheDocument();
    });
});
