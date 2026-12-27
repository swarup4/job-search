import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useDiscovery } from "@/component/DiscoveryContext";
import { DiscoverySources } from "@/component/DiscoverySources";

vi.mock("@/component/DiscoveryContext", () => ({ useDiscovery: vi.fn() }));

const source = (name, failedRuns, enabled = true) => ({
    id: name,
    name,
    enabled,
    failedRuns,
    notes: null,
    lastRunAt: null,
    lastResult: null,
});

function show(...sources) {
    useDiscovery.mockReturnValue({ sources, run: null, running: false, error: null, start: vi.fn(), setEnabled: vi.fn() });
    render(<DiscoverySources />);
}

describe("DiscoverySources", () => {
    it("names the companies that failed two runs in a row", () => {
        show(source("Acme", 2), source("Globex", 1), source("Initech", 3), source("Umbrella", 5, false));
        expect(screen.getByText("Failing: Acme, Initech")).toBeInTheDocument();
        expect(screen.getByText("failed 2 runs")).toBeInTheDocument();
        expect(screen.getByText("failed 3 runs")).toBeInTheDocument();
        expect(screen.getAllByText(/failed \d runs/)).toHaveLength(2);
    });

    it("cannot switch on a Capture-only company", () => {
        show({ ...source("Acme", 0, false), mode: "capture_only" });
        expect(screen.getByText(/Capture only/)).toBeInTheDocument();
        expect(screen.getByRole("switch", { name: "Enable Acme" })).toBeDisabled();
    });

    it("says nothing when none are failing", () => {
        show(source("Acme", 0), source("Globex", 1));
        expect(screen.queryByText(/Failing/)).not.toBeInTheDocument();
    });
});
