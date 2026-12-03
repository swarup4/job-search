import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Checkbox } from "@/component/ui/checkbox";
import { Toaster, dismiss, toast } from "@/component/ui/toast";
import { Dialog } from "@/component/ui/dialog";
import { Field, Input } from "@/component/ui/field";

describe("Checkbox", () => {
    it("is unchecked unless the parent says otherwise", () => {
        render(<Checkbox checked={false} />);
        expect(screen.getByRole("checkbox")).toHaveAttribute("aria-checked", "false");
    });

    it("reflects a checked parent", () => {
        render(<Checkbox checked />);
        expect(screen.getByRole("checkbox")).toHaveAttribute("aria-checked", "true");
    });

    it("asks the parent to flip it and keeps no state of its own", async () => {
        const onCheckedChange = vi.fn();
        render(<Checkbox checked={false} onCheckedChange={onCheckedChange} />);
        await userEvent.click(screen.getByRole("checkbox"));
        expect(onCheckedChange).toHaveBeenCalledWith(true);
        expect(screen.getByRole("checkbox")).toHaveAttribute("aria-checked", "false");
    });
});

describe("toast", () => {
    afterEach(() => {
        vi.useRealTimers();
    });

    it("shows a message in the live region and dismisses it on click", async () => {
        render(<Toaster />);
        act(() => {
            toast.success("Saved.");
        });
        expect(screen.getByText("Saved.")).toBeInTheDocument();
        expect(screen.getByText("Saved.").closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
        await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
        expect(screen.queryByText("Saved.")).toBeNull();
    });

    it("stacks several toasts and stringifies messages", () => {
        render(<Toaster />);
        act(() => {
            toast.info("One");
            toast.error(new Error("Two"));
        });
        expect(screen.getByText("One")).toBeInTheDocument();
        expect(screen.getByText("Error: Two")).toBeInTheDocument();
        act(() => {
            screen.getAllByRole("button", { name: "Dismiss" }).forEach((button) => button.click());
        });
    });

    it("never opens an empty toast", () => {
        render(<Toaster />);
        let id;
        act(() => {
            id = toast.error(undefined);
        });
        expect(id).toBeNull();
        expect(screen.queryByRole("button", { name: "Dismiss" })).toBeNull();
    });

    it.each([
        ["success", 4000],
        ["info", 5000],
        ["error", 8000],
    ])("auto-dismisses a %s after %ims", (tone, ms) => {
        vi.useFakeTimers();
        render(<Toaster />);
        act(() => {
            toast[tone]("Message");
        });
        act(() => vi.advanceTimersByTime(ms - 1));
        expect(screen.getByText("Message")).toBeInTheDocument();
        act(() => vi.advanceTimersByTime(1));
        expect(screen.queryByText("Message")).toBeNull();
    });

    it("dismiss of an unknown id is harmless", () => {
        expect(() => dismiss(123456)).not.toThrow();
    });

    it("places the stack by position, falling back to top-right", () => {
        const { container, rerender } = render(<Toaster position="bottom-left" />);
        expect(container.firstChild).toHaveClass("bottom-5", "left-5", "flex-col-reverse");
        rerender(<Toaster position="nowhere" />);
        expect(container.firstChild).toHaveClass("right-5", "flex-col");
    });
});

describe("Dialog", () => {
    it("opens as a modal named by its title and closes from its button", async () => {
        const onClose = vi.fn();
        const { rerender } = render(
            <Dialog open onClose={onClose} title="New API token" description="Read-only.">
                <p>Body</p>
            </Dialog>
        );
        const dialog = screen.getByRole("dialog", { name: "New API token" });
        expect(dialog).toHaveAttribute("open");
        expect(screen.getByText("Read-only.")).toBeInTheDocument();
        expect(document.body.style.overflow).toBe("hidden");
        await userEvent.click(screen.getByRole("button", { name: "Close" }));
        expect(onClose).toHaveBeenCalled();

        rerender(
            <Dialog open={false} onClose={onClose} title="New API token">
                <p>Body</p>
            </Dialog>
        );
        expect(document.body.style.overflow).toBe("");
    });
});

describe("Field", () => {
    it("labels its input and shows the error over the hint", () => {
        const { rerender } = render(
            <Field label="Email" hint="Your sign-in address.">
                <Input />
            </Field>
        );
        expect(screen.getByLabelText(/^Email/)).toBeInTheDocument();
        expect(screen.getByText("Your sign-in address.")).toBeInTheDocument();
        rerender(
            <Field label="Email" hint="Your sign-in address." error="Enter your email address.">
                <Input invalid />
            </Field>
        );
        expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
        expect(screen.queryByText("Your sign-in address.")).toBeNull();
        expect(screen.getByRole("textbox")).toHaveClass("border-risk-rule");
    });
});
