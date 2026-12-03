import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { MatchScore } from "@/component/MatchScore";
import { StatusChip } from "@/component/StatusChip";
import { ViewToggle } from "@/component/ViewToggle";
import { Signal } from "@/component/Signal";

describe("MatchScore", () => {
    it("shows the number, without a % below the large size", () => {
        const { container } = render(<MatchScore value={72} size="sm" />);
        expect(container).toHaveTextContent(/^72$/);
        expect(container.firstChild).toHaveClass("match-score", "match-score--sm");
        expect(container.firstChild).not.toHaveClass("match-score--strong");
    });

    it("adds % at the large size", () => {
        const { container } = render(<MatchScore value={72} size="lg" />);
        expect(container).toHaveTextContent("72%");
    });

    it("marks 80 and above as strong", () => {
        const { container } = render(<MatchScore value={80} />);
        expect(container.firstChild).toHaveClass("match-score--strong", "match-score--md");
    });

    it("shows a dash and no arc when unscored", () => {
        const { container } = render(<MatchScore value={null} />);
        expect(container).toHaveTextContent("—");
        expect(container.querySelectorAll("circle")).toHaveLength(1);
    });

    it("draws no arc for 0, which would paint a dot", () => {
        const { container } = render(<MatchScore value={0} />);
        expect(container).toHaveTextContent("0");
        expect(container.querySelectorAll("circle")).toHaveLength(1);
    });

    it("draws the arc proportionally", () => {
        const { container } = render(<MatchScore value={50} size="md" />);
        const arc = container.querySelectorAll("circle")[1];
        const dash = Number(arc.getAttribute("stroke-dasharray"));
        expect(Number(arc.getAttribute("stroke-dashoffset"))).toBeCloseTo(dash / 2);
    });

    it("falls back to the medium geometry for an unknown size", () => {
        const { container } = render(<MatchScore value={10} size="xl" />);
        expect(container.querySelector("svg")).toHaveAttribute("width", "48");
    });
});

describe("StatusChip", () => {
    it("derives the variant from the status", () => {
        render(<StatusChip status="Interview" />);
        expect(screen.getByText("Interview")).toHaveClass("status-chip", "status-chip--interview");
    });

    it("takes an explicit variant when the label would not make one", () => {
        render(<StatusChip status="No response" variant="no_response" />);
        expect(screen.getByText("No response")).toHaveClass("status-chip--no_response");
    });
});

describe("ViewToggle", () => {
    it("marks the current view and reports a change", async () => {
        const onChange = vi.fn();
        render(<ViewToggle view="list" onChange={onChange} />);
        const list = screen.getByRole("button", { name: "list view" });
        const grid = screen.getByRole("button", { name: "grid view" });
        expect(list).toHaveClass("text-primary");
        expect(grid).not.toHaveClass("text-primary");

        await userEvent.click(grid);
        expect(onChange).toHaveBeenCalledWith("grid");
    });
});

describe("Signal", () => {
    it("styles risk and attention differently", () => {
        render(
            <>
                <Signal kind="risk">Visa needed</Signal>
                <Signal kind="attention">Keywords await you</Signal>
            </>
        );
        expect(screen.getByText("Visa needed")).toHaveClass("bg-risk");
        expect(screen.getByText("Keywords await you")).toHaveClass("bg-attention");
    });
});
