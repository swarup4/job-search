import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ResumeReview } from "@/component/ResumeReview";
import { getBaseResume, listTemplates, renderTemplate, saveBaseResume } from "@/services";

vi.mock("@/services", () => ({
    ApiError: class ApiError extends Error {},
    getBaseResume: vi.fn(),
    getBaseResumePdf: vi.fn(),
    listTemplates: vi.fn(),
    renderTemplate: vi.fn(),
    saveBaseResume: vi.fn(),
}));

const tex = (name) => `\\begin{document}\n${name}\n\\section{Summary}\nHello\n\\end{document}`;
const stored = (name, templateId) => ({
    templateId, templateName: "Resume", tex: tex(name), updatedAt: "2026-12-25T10:00:00Z",
});

describe("ResumeReview", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
        listTemplates.mockResolvedValue([{ id: "one" }]);
        renderTemplate.mockResolvedValue({ tex: tex("New Name") });
        saveBaseResume.mockResolvedValue(stored("New Name", "one"));
    });

    it("offers to create the resume when there is none", async () => {
        getBaseResume.mockResolvedValue(null);
        render(<ResumeReview />);

        await userEvent.click(await screen.findByRole("button", { name: "Create resume" }));

        expect(saveBaseResume).toHaveBeenCalledWith({ templateId: "one", tex: tex("New Name") });
        expect(await screen.findAllByText("New Name")).not.toHaveLength(0);
    });

    it("regenerates from the live template, not the archived one the resume came from", async () => {
        getBaseResume.mockResolvedValue(stored("Old Name", "archived"));
        render(<ResumeReview />);
        expect(await screen.findAllByText("Old Name")).not.toHaveLength(0);

        await userEvent.click(screen.getByRole("button", { name: "Regenerate resume" }));

        expect(renderTemplate).toHaveBeenCalledWith("one");
        expect(await screen.findAllByText("New Name")).not.toHaveLength(0);
    });
});
