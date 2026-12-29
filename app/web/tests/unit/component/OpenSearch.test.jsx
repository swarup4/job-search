import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DiscoveryProvider } from "@/component/DiscoveryContext";
import { DiscoveryRunPanel } from "@/component/DiscoveryRunPanel";
import { DiscoverySources } from "@/component/DiscoverySources";
import { toListItem } from "@/component/JobList";
import { OpenSearchCompany } from "@/component/OpenSearchCompany";
import { followRun, getCompanyByName, listCareerSources, startRun, updateCareerSource } from "@/services";
import { renderWithStore } from "../render";

vi.mock("@/services", async (original) => ({
    ...(await original()),
    followRun: vi.fn(),
    getCompanyByName: vi.fn(),
    listCareerSources: vi.fn(),
    startRun: vi.fn(),
    updateCareerSource: vi.fn(),
}));

const RUN = {
    id: "r1", status: "running", companies: 1, limit: null, results: [], searches: [], openSearch: true,
    openCompanies: null, directory: null, filters: { titles: ["AI"], locations: ["India"] },
    startedAt: new Date().toISOString(), finishedAt: null,
};

beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    listCareerSources.mockResolvedValue([{ id: "s1", name: "Acme", enabled: true, failedRuns: 0 }]);
    startRun.mockResolvedValue(RUN);
    followRun.mockReturnValue(new Promise(() => {}));
});

const page = () =>
    renderWithStore(
        <DiscoveryProvider>
            <DiscoverySources />
            <DiscoveryRunPanel />
        </DiscoveryProvider>
    );
const theSwitch = () => screen.getByRole("switch", { name: "Open search" });

describe("the open search switch", () => {
    it("is off until you turn it on, and a run then says nothing about it", async () => {
        page();
        expect(theSwitch()).toHaveAttribute("aria-checked", "false");
        await waitFor(() => expect(screen.getByRole("button", { name: "Run discovery" })).toBeEnabled());
        await userEvent.click(screen.getByRole("button", { name: "Run discovery" }));
        expect(startRun).toHaveBeenCalledWith("discovery", undefined);
    });

    it("is sent with the run, and remembered", async () => {
        const { unmount } = page();
        await waitFor(() => expect(screen.getByRole("button", { name: "Run discovery" })).toBeEnabled());
        await userEvent.click(theSwitch());
        await userEvent.click(screen.getByRole("button", { name: "Run discovery" }));
        expect(startRun).toHaveBeenCalledWith("discovery", { openSearch: true });

        unmount();
        page();
        expect(theSwitch()).toHaveAttribute("aria-checked", "true");
    });

    it("shows the directory check, then how many companies were added to the run", async () => {
        let send;
        followRun.mockImplementation((_, { onEvent }) => {
            send = onEvent;
            return new Promise(() => {});
        });
        page();
        await waitFor(() => expect(screen.getByRole("button", { name: "Run discovery" })).toBeEnabled());
        await userEvent.click(screen.getByRole("button", { name: "Run discovery" }));
        expect(await screen.findByText("after your companies")).toBeInTheDocument();

        const directory = { checked: 1200, total: 6000, added: 80, error: null };
        send({ type: "open_search", companies: 1, openCompanies: null, directory });
        expect(await screen.findByText("1,200 of 6,000 · 80 added")).toBeInTheDocument();

        send({ type: "open_search", companies: 201, openCompanies: 200, directory: { ...directory, error: "no network" } });
        expect(await screen.findByText("200 companies outside your list")).toBeInTheDocument();
        expect(screen.getByText(/could not be looked up.*no network/)).toBeInTheDocument();
        expect(screen.getByText("0 of 201")).toBeInTheDocument();
    });
});

describe("a company open search found", () => {
    const FOUND = { id: "c1", name: "Rubrik", directory: true, enabled: true };

    it("joins the list", async () => {
        getCompanyByName.mockResolvedValue(FOUND);
        updateCareerSource.mockResolvedValue({ ...FOUND, directory: false });
        render(<OpenSearchCompany name="Rubrik" />);
        await userEvent.click(await screen.findByRole("button", { name: "Add company" }));
        expect(updateCareerSource).toHaveBeenCalledWith("c1", { directory: false, enabled: true });
        expect(await screen.findByText("On your company list.")).toBeInTheDocument();
        expect(screen.queryByRole("button")).toBeNull();
    });

    it("can be hidden, and the hiding undone", async () => {
        getCompanyByName.mockResolvedValue(FOUND);
        updateCareerSource.mockResolvedValueOnce({ ...FOUND, enabled: false }).mockResolvedValueOnce(FOUND);
        render(<OpenSearchCompany name="Rubrik" />);
        await userEvent.click(await screen.findByRole("button", { name: "Hide company" }));
        expect(updateCareerSource).toHaveBeenCalledWith("c1", { enabled: false });
        await userEvent.click(await screen.findByRole("button", { name: "Undo hide" }));
        expect(updateCareerSource).toHaveBeenLastCalledWith("c1", { enabled: true });
    });

    it("keeps its buttons when the change fails", async () => {
        getCompanyByName.mockResolvedValue(FOUND);
        updateCareerSource.mockRejectedValue(new Error("down"));
        render(<OpenSearchCompany name="Rubrik" />);
        await userEvent.click(await screen.findByRole("button", { name: "Hide company" }));
        expect(await screen.findByText("Could not reach the company list.")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Hide company" })).toBeEnabled();
    });
});

it("labels its jobs, and leaves others as they were", () => {
    const job = { id: "j1", title: "AI Engineer", company: "Rubrik", source: "career_page" };
    expect(toListItem({ ...job, openSearch: true }).source).toBe("Open search");
    expect(toListItem(job).source).toBe("Career page");
});
