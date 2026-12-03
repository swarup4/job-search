import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ShortlistButton } from "@/component/ShortlistButton";
import { toast } from "@/component/ui/toast";
import { ApiError } from "@/services";

vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

describe("ShortlistButton", () => {
    it("shows its label at the default size", () => {
        render(<ShortlistButton />);
        const button = screen.getByRole("button", { name: "Add to shortlist" });
        expect(button).toHaveAttribute("aria-pressed", "false");
        expect(button).toHaveTextContent("Shortlist");
    });

    it("toggles locally without onToggle", async () => {
        render(<ShortlistButton shortlisted />);
        const button = screen.getByRole("button", { name: "Remove from shortlist" });
        expect(button).toHaveTextContent("Shortlisted");
        await userEvent.click(button);
        expect(screen.getByRole("button", { name: "Add to shortlist" })).toHaveAttribute("aria-pressed", "false");
        expect(toast.success).not.toHaveBeenCalled();
    });

    it("saves through onToggle and confirms", async () => {
        const onToggle = vi.fn().mockResolvedValue(undefined);
        render(<ShortlistButton size="sm" onToggle={onToggle} />);
        await userEvent.click(screen.getByRole("button", { name: "Add to shortlist" }));
        expect(onToggle).toHaveBeenCalledWith(true);
        await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Added to your shortlist."));
        expect(screen.getByRole("button", { name: "Remove from shortlist" })).toHaveAttribute("aria-pressed", "true");
    });

    it("snaps back and shows the server's reason when the save is refused", async () => {
        const onToggle = vi.fn().mockRejectedValue(new ApiError("Already applied — change its status instead.", { status: 409 }));
        render(<ShortlistButton shortlisted onToggle={onToggle} />);
        await userEvent.click(screen.getByRole("button", { name: "Remove from shortlist" }));
        expect(onToggle).toHaveBeenCalledWith(false);
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Already applied — change its status instead."));
        expect(screen.getByRole("button", { name: "Remove from shortlist" })).toHaveAttribute("aria-pressed", "true");
    });

    it.each([
        [false, "Could not add this job to your shortlist."],
        [true, "Could not remove this job from your shortlist."],
    ])("uses a generic message for an unexpected failure (shortlisted=%s)", async (shortlisted, message) => {
        render(<ShortlistButton shortlisted={shortlisted} onToggle={vi.fn().mockRejectedValue(new Error("x"))} />);
        await userEvent.click(screen.getByRole("button"));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith(message));
    });

    it("does not let the click reach a surrounding link", async () => {
        const onClick = vi.fn();
        render(
            // eslint-disable-next-line jsx-a11y/click-events-have-key-events
            <div onClick={onClick}>
                <ShortlistButton />
            </div>
        );
        await userEvent.click(screen.getByRole("button"));
        expect(onClick).not.toHaveBeenCalled();
    });

    it("is disabled while saving", async () => {
        let finish;
        const onToggle = vi.fn(() => new Promise((resolve) => (finish = resolve)));
        render(<ShortlistButton onToggle={onToggle} />);
        await userEvent.click(screen.getByRole("button"));
        expect(screen.getByRole("button")).toBeDisabled();
        finish();
        await waitFor(() => expect(screen.getByRole("button")).toBeEnabled());
    });
});
