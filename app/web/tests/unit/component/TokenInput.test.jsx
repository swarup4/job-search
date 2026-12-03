import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { TokenInput } from "@/component/ui/token-input";

/** A controlled host, so the component behaves as it does on a screen. */
function Host({ initial = [], onChange, ...props }) {
    const [items, setItems] = useState(initial);
    return (
        <TokenInput
            items={items}
            onChange={(next) => {
                setItems(next);
                onChange?.(next);
            }}
            placeholder="Add a keyword"
            {...props}
        />
    );
}

const input = () => screen.getByRole(screen.queryByRole("combobox") ? "combobox" : "textbox");

describe("TokenInput", () => {
    it("adds a token on Enter and on comma, trimming it", async () => {
        const onChange = vi.fn();
        render(<Host onChange={onChange} />);
        await userEvent.type(input(), "  Python  {Enter}Go,");
        expect(onChange).toHaveBeenLastCalledWith(["Python", "Go"]);
        expect(screen.getByText("Python")).toBeInTheDocument();
        expect(input()).toHaveValue("");
    });

    it("shows the placeholder only while empty", async () => {
        render(<Host />);
        expect(input()).toHaveAttribute("placeholder", "Add a keyword");
        await userEvent.type(input(), "Python{Enter}");
        expect(input()).toHaveAttribute("placeholder", "");
    });

    it("ignores repeats regardless of case, and blank entries", async () => {
        const onChange = vi.fn();
        render(<Host initial={["Python"]} onChange={onChange} />);
        await userEvent.type(input(), "python{Enter}   {Enter}");
        expect(onChange).not.toHaveBeenCalled();
    });

    it("removes a token with its × button", async () => {
        const onChange = vi.fn();
        render(<Host initial={["Python", "Go"]} onChange={onChange} />);
        await userEvent.click(screen.getByRole("button", { name: "Remove Python" }));
        expect(onChange).toHaveBeenLastCalledWith(["Go"]);
    });

    it("drops the last token on Backspace in an empty box", async () => {
        const onChange = vi.fn();
        render(<Host initial={["Python", "Go"]} onChange={onChange} />);
        await userEvent.type(input(), "{Backspace}");
        expect(onChange).toHaveBeenLastCalledWith(["Python"]);
    });

    it("keeps tokens when Backspace edits typed text", async () => {
        const onChange = vi.fn();
        render(<Host initial={["Python"]} onChange={onChange} />);
        await userEvent.type(input(), "Ru{Backspace}");
        expect(onChange).not.toHaveBeenCalled();
        expect(input()).toHaveValue("R");
    });

    it("adds what was typed when the box loses focus", async () => {
        const onChange = vi.fn();
        render(<Host onChange={onChange} />);
        await userEvent.type(input(), "Rust");
        await userEvent.tab();
        expect(onChange).toHaveBeenLastCalledWith(["Rust"]);
    });

    it("runs onEnterEmpty on Enter with nothing typed", async () => {
        const onEnterEmpty = vi.fn();
        const onChange = vi.fn();
        render(<Host initial={["Python"]} onChange={onChange} onEnterEmpty={onEnterEmpty} />);
        await userEvent.type(input(), "{Enter}");
        expect(onEnterEmpty).toHaveBeenCalledTimes(1);
        expect(onChange).not.toHaveBeenCalled();
        await userEvent.type(input(), "Go{Enter}");
        expect(onEnterEmpty).toHaveBeenCalledTimes(1);
        expect(onChange).toHaveBeenLastCalledWith(["Python", "Go"]);
    });

    it("disables editing", () => {
        render(<Host initial={["Python"]} disabled />);
        expect(input()).toBeDisabled();
        expect(screen.getByRole("button", { name: "Remove Python" })).toBeDisabled();
    });

    describe("suggestions", () => {
        const suggestions = ["FastAPI", "Flask", "Django", "React", "SciPy"];

        it("offers nothing until something is typed", () => {
            render(<Host suggestions={suggestions} />);
            expect(screen.getByRole("combobox")).toHaveAttribute("aria-expanded", "false");
            expect(screen.queryByRole("listbox")).toBeNull();
        });

        it("lists prefix matches before substring matches, skipping picked ones", async () => {
            render(<Host initial={["Flask"]} suggestions={suggestions} />);
            await userEvent.type(screen.getByRole("combobox"), "f");
            expect(screen.getByRole("combobox")).toHaveAttribute("aria-expanded", "true");
            expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["FastAPI"]);
            await userEvent.clear(screen.getByRole("combobox"));
            await userEvent.type(screen.getByRole("combobox"), "py");
            expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["SciPy"]);
        });

        it("caps the list at eight", async () => {
            const many = Array.from({ length: 12 }, (_, i) => `Tool${i}`);
            render(<Host suggestions={many} />);
            await userEvent.type(screen.getByRole("combobox"), "tool");
            expect(screen.getAllByRole("option")).toHaveLength(8);
        });

        it("moves with arrows, wraps, and picks with Enter", async () => {
            const onChange = vi.fn();
            render(<Host suggestions={suggestions} onChange={onChange} />);
            const box = screen.getByRole("combobox");
            await userEvent.type(box, "a");
            const options = () => screen.getAllByRole("option");
            expect(options().map((o) => o.textContent)).toEqual(["FastAPI", "Flask", "Django", "React"]);
            await userEvent.keyboard("{ArrowDown}");
            expect(options()[0]).toHaveAttribute("aria-selected", "true");
            await userEvent.keyboard("{ArrowUp}");
            expect(options()[3]).toHaveAttribute("aria-selected", "true");
            await userEvent.keyboard("{ArrowDown}{ArrowDown}");
            expect(options()[1]).toHaveAttribute("aria-selected", "true");
            await userEvent.keyboard("{Enter}");
            expect(onChange).toHaveBeenLastCalledWith(["Flask"]);
            expect(box).toHaveValue("");
        });

        it("ArrowUp from no highlight goes to the last option", async () => {
            render(<Host suggestions={suggestions} />);
            await userEvent.type(screen.getByRole("combobox"), "a");
            await userEvent.keyboard("{ArrowUp}");
            expect(screen.getByRole("option", { name: "React" })).toHaveAttribute("aria-selected", "true");
        });

        it("picks with the mouse without also adding the typed text", async () => {
            const onChange = vi.fn();
            render(<Host suggestions={suggestions} onChange={onChange} />);
            await userEvent.type(screen.getByRole("combobox"), "dj");
            await userEvent.click(screen.getByRole("option", { name: "Django" }));
            expect(onChange).toHaveBeenCalledTimes(1);
            expect(onChange).toHaveBeenLastCalledWith(["Django"]);
        });

        it("closes on Escape and reopens on typing", async () => {
            render(<Host suggestions={suggestions} />);
            const box = screen.getByRole("combobox");
            await userEvent.type(box, "re");
            await userEvent.keyboard("{Escape}");
            expect(screen.queryByRole("listbox")).toBeNull();
            await userEvent.type(box, "a");
            expect(screen.getByRole("option", { name: "React" })).toBeInTheDocument();
        });

        it("adds the typed text on Enter when no option is highlighted", async () => {
            const onChange = vi.fn();
            render(<Host suggestions={suggestions} onChange={onChange} />);
            await userEvent.type(screen.getByRole("combobox"), "Fast{Enter}");
            expect(onChange).toHaveBeenLastCalledWith(["Fast"]);
        });
    });
});
