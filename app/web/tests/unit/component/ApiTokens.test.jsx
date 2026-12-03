import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiTokens } from "@/component/ApiTokens";
import { toast } from "@/component/ui/toast";
import { ApiError, createApiToken, listApiTokens, revokeApiToken } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    createApiToken: vi.fn(),
    listApiTokens: vi.fn(),
    revokeApiToken: vi.fn(),
}));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const token = (id, name, lastUsedAt = null) => ({ id, name, createdAt: new Date().toISOString(), lastUsedAt });

describe("ApiTokens", () => {
    it("lists live tokens", async () => {
        listApiTokens.mockResolvedValue([token("t1", "laptop"), token("t2", "desktop", new Date().toISOString())]);
        render(<ApiTokens />);
        expect(await screen.findByText("laptop")).toBeInTheDocument();
        expect(screen.getByText("desktop")).toBeInTheDocument();
        expect(screen.getByText(/never used/)).toBeInTheDocument();
        expect(screen.getByText(/used just now/)).toBeInTheDocument();
    });

    it("says when there are none", async () => {
        listApiTokens.mockResolvedValue([]);
        render(<ApiTokens />);
        expect(await screen.findByText("No tokens yet.")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "New token" })).toBeEnabled();
    });

    it("keeps New token disabled until the list loads", () => {
        listApiTokens.mockReturnValue(new Promise(() => {}));
        render(<ApiTokens />);
        expect(screen.getByRole("button", { name: "New token" })).toBeDisabled();
    });

    it("shows why the list could not load", async () => {
        listApiTokens.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        render(<ApiTokens />);
        expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
    });

    it("refuses a sixth token", async () => {
        listApiTokens.mockResolvedValue([1, 2, 3, 4, 5].map((n) => token(`t${n}`, `token ${n}`)));
        render(<ApiTokens />);
        await screen.findByText("token 5");
        expect(screen.getByRole("button", { name: "New token" })).toBeDisabled();
    });

    it("creates a token and shows its secret once", async () => {
        listApiTokens.mockResolvedValue([]);
        createApiToken.mockResolvedValue({ ...token("t9", "laptop"), token: "jp_secret_value" });
        render(<ApiTokens />);
        await userEvent.click(await screen.findByRole("button", { name: "New token" }));

        const dialog = screen.getByRole("dialog", { name: "New API token" });
        const create = within(dialog).getByRole("button", { name: "Create token" });
        expect(create).toBeDisabled();
        await userEvent.type(within(dialog).getByLabelText("Name"), "  laptop  ");
        await userEvent.click(create);

        expect(createApiToken).toHaveBeenCalledWith("laptop");
        const shown = await screen.findByRole("dialog", { name: "Copy your token now" });
        expect(within(shown).getByDisplayValue("jp_secret_value")).toBeInTheDocument();
        expect(within(shown).getByText("export JOBPILOT_PAT=jp_secret_value")).toBeInTheDocument();
        expect(screen.getByText("laptop")).toBeInTheDocument();

        await userEvent.click(within(shown).getByRole("button", { name: "Done" }));
        expect(screen.queryByDisplayValue("jp_secret_value")).toBeNull();
    });

    it("copies the secret to the clipboard", async () => {
        listApiTokens.mockResolvedValue([]);
        createApiToken.mockResolvedValue({ ...token("t9", "laptop"), token: "jp_secret_value" });
        const writeText = vi.fn().mockResolvedValue(undefined);
        render(<ApiTokens />);
        await userEvent.click(await screen.findByRole("button", { name: "New token" }));
        await userEvent.type(screen.getByLabelText("Name"), "laptop");
        await userEvent.click(screen.getByRole("button", { name: "Create token" }));
        await screen.findByRole("dialog", { name: "Copy your token now" });
        Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
        await userEvent.click(screen.getByRole("button", { name: "Copy token" }));
        expect(writeText).toHaveBeenCalledWith("jp_secret_value");
        expect(toast.success).toHaveBeenCalledWith("Token copied.");
    });

    it("shows a create failure", async () => {
        listApiTokens.mockResolvedValue([]);
        createApiToken.mockRejectedValue(new ApiError("At most 5 tokens.", { status: 409 }));
        render(<ApiTokens />);
        await userEvent.click(await screen.findByRole("button", { name: "New token" }));
        await userEvent.type(screen.getByLabelText("Name"), "laptop");
        await userEvent.click(screen.getByRole("button", { name: "Create token" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("At most 5 tokens."));
        expect(screen.getByRole("dialog", { name: "New API token" })).toBeInTheDocument();
    });

    it("revokes only after a second, confirming click", async () => {
        listApiTokens.mockResolvedValue([token("t1", "laptop"), token("t2", "desktop")]);
        revokeApiToken.mockResolvedValue(undefined);
        render(<ApiTokens />);
        await screen.findByText("laptop");

        await userEvent.click(screen.getAllByRole("button", { name: "Revoke" })[0]);
        expect(revokeApiToken).not.toHaveBeenCalled();
        expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();

        await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
        expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();

        await userEvent.click(screen.getAllByRole("button", { name: "Revoke" })[0]);
        const buttons = screen.getAllByRole("button", { name: "Revoke" });
        // Confirming replaces the row's Revoke with Cancel + Revoke; the second desktop row keeps its own.
        await userEvent.click(buttons[0]);
        expect(revokeApiToken).toHaveBeenCalledWith("t1");
        await waitFor(() => expect(screen.queryByText("laptop")).toBeNull());
        expect(toast.success).toHaveBeenCalledWith("Revoked “laptop”.");
        expect(screen.getByText("desktop")).toBeInTheDocument();
    });

    it("keeps the token when revoking fails", async () => {
        listApiTokens.mockResolvedValue([token("t1", "laptop")]);
        revokeApiToken.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        render(<ApiTokens />);
        await screen.findByText("laptop");
        await userEvent.click(screen.getByRole("button", { name: "Revoke" }));
        await userEvent.click(screen.getByRole("button", { name: "Revoke" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Database unavailable"));
        expect(screen.getByText("laptop")).toBeInTheDocument();
    });
});
