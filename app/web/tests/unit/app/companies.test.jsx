import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Page from "@/app/(app)/companies/page";
import { toast } from "@/component/ui/toast";
import { ApiError, createCareerSource, detectCompany, listCareerSources, testBoard, updateCareerSource } from "@/services";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    createCareerSource: vi.fn(),
    detectCompany: vi.fn(),
    listCareerSources: vi.fn(),
    testBoard: vi.fn(),
    updateCareerSource: vi.fn(),
}));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const source = (id, name, over = {}) => ({
    id,
    name,
    careersUrl: `https://jobs.lever.co/${id}`,
    mode: "scrape",
    platform: "lever",
    config: { board: id },
    enabled: true,
    notes: null,
    lastRunAt: null,
    lastResult: null,
    failedRuns: 0,
    ...over,
});
const SOURCES = [
    source("acme", "Acme"),
    source("globex", "Globex", { platform: "greenhouse", failedRuns: 3 }),
    source("zoom", "Zoom", { mode: "capture_only", platform: null, config: {}, enabled: false }),
];
const LEVER = { careersUrl: "https://jobs.lever.co/initech", platform: "lever", config: { board: "initech" }, blocked: false, reason: null };

async function open() {
    render(<Page />);
    await screen.findByText("Acme");
}

async function openAdd(address) {
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Add company" }));
    await userEvent.type(screen.getByLabelText("Careers address"), address);
    await userEvent.click(screen.getByRole("button", { name: "Find platform" }));
}

const submit = () => within(screen.getByRole("dialog")).getByRole("button", { name: /Add company|Save changes/ });

beforeEach(() => {
    vi.clearAllMocks();
    listCareerSources.mockResolvedValue(SOURCES);
    createCareerSource.mockResolvedValue({ id: "new" });
    updateCareerSource.mockResolvedValue({});
});

describe("Companies", () => {
    it("lists every company, naming the failing one", async () => {
        await open();
        expect(screen.getByText("failed 3 runs")).toBeInTheDocument();
        expect(screen.getByRole("switch", { name: "Switch on Zoom" })).toBeDisabled();
    });

    it("filters by name, state and platform", async () => {
        await open();
        await userEvent.type(screen.getByLabelText("Search companies"), "glob");
        expect(screen.queryByText("Acme")).not.toBeInTheDocument();
        expect(screen.getByText("Globex")).toBeInTheDocument();

        await userEvent.clear(screen.getByLabelText("Search companies"));
        await userEvent.selectOptions(screen.getByLabelText("Show"), "capture");
        expect(screen.getByText("Zoom")).toBeInTheDocument();
        expect(screen.queryByText("Globex")).not.toBeInTheDocument();

        await userEvent.selectOptions(screen.getByLabelText("Platform"), "lever");
        expect(screen.getByText("No company matches.")).toBeInTheDocument();
    });

    it("puts the switch back when the server refuses", async () => {
        updateCareerSource.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        await open();
        await userEvent.click(screen.getByRole("switch", { name: "Switch off Acme" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Database unavailable"));
        expect(screen.getByRole("switch", { name: "Switch off Acme" })).toBeChecked();
    });

    it("says why the list could not load", async () => {
        listCareerSources.mockRejectedValue(new ApiError("Cannot reach the API"));
        render(<Page />);
        expect(await screen.findByText("Cannot reach the API")).toBeInTheDocument();
    });

    it("adds a company from its careers address", async () => {
        detectCompany.mockResolvedValue(LEVER);
        await openAdd("https://initech.com/careers");
        expect(await screen.findByText(/Found Lever: initech/)).toBeInTheDocument();
        expect(submit()).toBeDisabled();

        await userEvent.type(screen.getByLabelText("Name"), " Initech ");
        await userEvent.click(submit());
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(createCareerSource).toHaveBeenCalledWith({
            name: "Initech",
            careersUrl: LEVER.careersUrl,
            mode: "scrape",
            platform: "lever",
            config: { board: "initech" },
        });
        expect(listCareerSources).toHaveBeenCalledTimes(2);
    });

    it("offers Capture only when the site refuses crawlers", async () => {
        const url = "https://initech.com/careers";
        detectCompany.mockResolvedValue({ careersUrl: url, platform: null, config: {}, blocked: true, reason: "Its robots.txt says no." });
        await openAdd(url);
        expect(await screen.findByText("Its robots.txt says no.")).toBeInTheDocument();
        await userEvent.type(screen.getByLabelText("Name"), "Initech");
        await userEvent.click(submit());
        await waitFor(() =>
            expect(createCareerSource).toHaveBeenCalledWith({ name: "Initech", careersUrl: url, mode: "capture_only" })
        );
    });

    it("warns when another company already reads the board", async () => {
        detectCompany.mockResolvedValue({ ...LEVER, config: { board: "ACME" } });
        await openAdd("https://jobs.lever.co/ACME");
        await userEvent.type(screen.getByLabelText("Name"), "Acme Labs");
        expect(screen.getByText(/Acme already reads this board/)).toBeInTheDocument();
    });

    it("keeps the dialog open with the reason when saving is refused", async () => {
        detectCompany.mockResolvedValue(LEVER);
        createCareerSource.mockRejectedValue(new ApiError("career source 'Acme' already exists", { status: 409 }));
        await openAdd("https://jobs.lever.co/initech");
        await userEvent.type(screen.getByLabelText("Name"), "Acme");
        await userEvent.click(submit());
        expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
        expect(submit()).toBeEnabled();
    });

    it("tests the settings on screen without saving, and drops the result once they change", async () => {
        const answer = { fetched: 40, matches: [{ title: "LLM Engineer", location: "Pune" }], otherTitles: [], failed: 0, blocked: false, error: null };
        testBoard.mockResolvedValue(answer);
        await open();
        await userEvent.click(screen.getByRole("button", { name: "Edit Acme" }));
        await userEvent.type(screen.getByLabelText("Board"), "2");
        await userEvent.click(screen.getByRole("button", { name: "Test" }));
        expect(await screen.findByText("LLM Engineer — Pune")).toBeInTheDocument();
        expect(testBoard).toHaveBeenCalledWith("lever", { board: "acme2" });
        expect(updateCareerSource).not.toHaveBeenCalled();

        await userEvent.type(screen.getByLabelText("Board"), "3");
        expect(screen.queryByText("LLM Engineer — Pune")).not.toBeInTheDocument();
    });

    it("says when a board has nothing that matches, or cannot be read", async () => {
        const empty = { fetched: 22, matches: [], otherTitles: ["Interest form"], failed: 0, blocked: false, error: null };
        testBoard.mockResolvedValueOnce(empty).mockResolvedValueOnce({ ...empty, error: "404 Not Found" });
        await open();
        await userEvent.click(screen.getByRole("button", { name: "Edit Acme" }));
        await userEvent.click(screen.getByRole("button", { name: "Test" }));
        expect(await screen.findByText(/Read 22 listings, but found none/)).toBeInTheDocument();
        expect(screen.getByText(/Interest form/)).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "Test" }));
        expect(await screen.findByText(/could not be read\. 404 Not Found/)).toBeInTheDocument();
    });

    it("edits the settings but never the name", async () => {
        await open();
        await userEvent.click(screen.getByRole("button", { name: "Edit Acme" }));
        expect(screen.getByLabelText(/^Name/)).toBeDisabled();
        // Its own board is not a duplicate of itself.
        expect(screen.queryByText(/already reads this board/)).not.toBeInTheDocument();

        await userEvent.clear(screen.getByLabelText("Board"));
        expect(submit()).toBeDisabled();
        await userEvent.type(screen.getByLabelText("Board"), "acme-india");
        await userEvent.click(submit());
        await waitFor(() =>
            expect(updateCareerSource).toHaveBeenCalledWith("acme", {
                careersUrl: "https://jobs.lever.co/acme",
                mode: "scrape",
                platform: "lever",
                config: { board: "acme-india" },
            })
        );
    });

    it("tests and saves a company whose platform has no settings", async () => {
        const address = "https://www.atlassian.com/company/careers";
        listCareerSources.mockResolvedValue([...SOURCES, source("at", "Atlassian", { platform: "atlassian", config: {} })]);
        testBoard.mockResolvedValue({ fetched: 201, matches: [], otherTitles: [], failed: 0, blocked: false, error: null });
        await open();
        await userEvent.click(screen.getByRole("button", { name: "Edit Atlassian" }));
        await userEvent.click(screen.getByRole("button", { name: "Test" }));
        await waitFor(() => expect(testBoard).toHaveBeenCalledWith("atlassian", {}));

        await userEvent.clear(screen.getByLabelText("Careers address"));
        await userEvent.type(screen.getByLabelText("Careers address"), address);
        await userEvent.click(submit());
        await waitFor(() =>
            expect(updateCareerSource).toHaveBeenCalledWith("at", {
                careersUrl: address,
                mode: "scrape",
                platform: "atlassian",
                config: {},
            })
        );
    });
});
