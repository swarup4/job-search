import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AppShell } from "@/layout/AppShell";
import { getStatus, getTierSettings } from "@/services";
import { sessionRestored } from "@/store/auth/authSlice";
import { readSession } from "@/lib/session";
import { STATUS, renderWithStore } from "../render";
import { router } from "../next.js";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    getErrorLog: vi.fn().mockResolvedValue([]),
    getStatus: vi.fn(),
    getTierSettings: vi.fn(),
}));

const user = { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" };

describe("AppShell", () => {
    it("renders nothing and does not redirect while the session is still unknown", () => {
        const { container } = renderWithStore(<AppShell>page</AppShell>);
        expect(container).toBeEmptyDOMElement();
        expect(router.replace).not.toHaveBeenCalled();
    });

    it("sends a signed-out visitor to the login page", async () => {
        const { container } = renderWithStore(<AppShell>page</AppShell>, { actions: [sessionRestored()] });
        await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
        expect(container).toBeEmptyDOMElement();
    });

    it("renders the page with header and sidebar, and loads the status", async () => {
        getStatus.mockResolvedValue({ ...STATUS, badges: { ...STATUS.badges, pending: 2, shortlisted: 3 } });
        getTierSettings.mockResolvedValue({ models: { generation: "local-model", generationHost: "localhost" } });
        const { store } = renderWithStore(<AppShell>page body</AppShell>, { user });

        expect(screen.getByText("page body")).toBeInTheDocument();
        expect(screen.getAllByText("Test User").length).toBeGreaterThan(0);
        await waitFor(() => expect(store.getState().status.badges.pending).toBe(2));
        expect(await screen.findByText("local-model · local")).toBeInTheDocument();
        for (const label of ["Pipeline", "Search jobs", "Shortlist", "Applications", "Settings"]) {
            expect(screen.getAllByRole("link", { name: new RegExp(label) }).length).toBeGreaterThan(0);
        }
    });

    it("says the AI tier is offline when its settings cannot be read", async () => {
        getStatus.mockResolvedValue(null);
        getTierSettings.mockRejectedValue(new Error("offline"));
        renderWithStore(<AppShell>page</AppShell>, { user });
        expect(await screen.findByText("AI tier offline")).toBeInTheDocument();
    });

    it("signs out: clears the session and goes to login", async () => {
        getStatus.mockResolvedValue(null);
        getTierSettings.mockResolvedValue({ models: { generation: "m", generationHost: "localhost" } });
        const { store } = renderWithStore(<AppShell>page</AppShell>, { user });
        await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
        expect(readSession()).toBeNull();
        expect(store.getState().auth.status).toBe("anonymous");
        await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
    });
});
