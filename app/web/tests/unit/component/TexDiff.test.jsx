import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TexDiff } from "@/component/TexDiff";

describe("TexDiff", () => {
    it("renders context lines plainly with their numbers", () => {
        const { container } = render(<TexDiff hunks={[{ n: 4, text: "\\section{Skills}" }]} />);
        expect(screen.getByText("\\section{Skills}")).toBeInTheDocument();
        expect(screen.getByText("4")).toBeInTheDocument();
        expect(container.querySelector(".bg-added")).toBeNull();
        expect(container.querySelector(".line-through")).toBeNull();
    });

    it("marks an added line with + and shows what it replaced, struck through", () => {
        const { container } = render(
            <TexDiff hunks={[{ n: 7, text: "Python, GraphQL", add: true, was: "Python" }]} />
        );
        expect(screen.getByText("+")).toBeInTheDocument();
        expect(screen.getByText("Python, GraphQL").closest(".bg-added")).not.toBeNull();
        expect(screen.getByText("Python")).toHaveClass("line-through");
        expect(screen.getByText("−")).toBeInTheDocument();
        expect(screen.getAllByText("7")).toHaveLength(2);
        expect(container.querySelectorAll(".bg-added")).toHaveLength(1);
    });

    it("shows a pure addition without a removed line", () => {
        render(<TexDiff hunks={[{ n: 2, text: "new line", add: true, was: null }]} />);
        expect(screen.queryByText("−")).toBeNull();
    });

    it("draws a divider for a gap between hunks", () => {
        const { container } = render(
            <TexDiff hunks={[{ n: 1, text: "a" }, { gap: true }, { n: 20, text: "b" }]} />
        );
        expect(container.querySelectorAll(".bg-border")).toHaveLength(1);
        expect(screen.getByText("a")).toBeInTheDocument();
        expect(screen.getByText("b")).toBeInTheDocument();
    });

    it("renders nothing for no hunks", () => {
        const { container } = render(<TexDiff hunks={[]} />);
        expect(container).toBeEmptyDOMElement();
    });
});
