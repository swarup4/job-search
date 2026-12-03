import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileIdentity } from "@/component/ProfileIdentity";
import { EducationSection } from "@/component/EducationSection";
import { CertificationsSection } from "@/component/CertificationsSection";
import { SkillsSection } from "@/component/SkillsSection";
import { toast } from "@/component/ui/toast";
import {
    ApiError,
    addCertification,
    addEducation,
    addSkill,
    createProfile,
    updateEducation,
    updateProfile,
    updateSkill,
} from "@/services";
import { updateAccount } from "@/services/auth";
import { profileLoaded } from "@/store/profile/profileSlice";
import { renderWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({
    ...(await importOriginal()),
    addCertification: vi.fn(),
    addEducation: vi.fn(),
    addSkill: vi.fn(),
    createProfile: vi.fn(),
    updateCertification: vi.fn(),
    updateEducation: vi.fn(),
    updateProfile: vi.fn(),
    updateSkill: vi.fn(),
}));
vi.mock("@/services/auth", () => ({ updateAccount: vi.fn() }));
vi.mock("@/component/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const user = { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" };
const aggregate = (overrides = {}) => ({
    name: "Test User",
    email: "user@example.com",
    role: "Engineer",
    profile: {
        headline: "Builds things",
        phone: "555 010 0000",
        location: "Springfield",
        summary: "",
        links: [],
        languages: [],
    },
    work: [],
    education: [],
    skill: [],
    certification: [],
    ...overrides,
});

const renderLoaded = (ui, data = aggregate()) => renderWithStore(ui, { user, actions: [profileLoaded(data)] });

describe("ProfileIdentity", () => {
    let u;
    beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        u = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    });
    afterEach(() => vi.useRealTimers());

    const save = () => screen.getByRole("button", { name: "Save changes" });
    const settle = () => act(() => vi.advanceTimersByTime(2000));

    it("keeps Save disabled until something changes", () => {
        renderLoaded(<ProfileIdentity />);
        expect(save()).toBeDisabled();
        expect(screen.queryByText("Unsaved changes")).toBeNull();
    });

    it("flags stored data that is already invalid as soon as it loads", async () => {
        renderLoaded(<ProfileIdentity />, aggregate({ profile: { ...aggregate().profile, phone: "" } }));
        expect(await screen.findByText("Enter your phone number.")).toBeInTheDocument();
    });

    it("shows a message when a required field is cleared", async () => {
        renderLoaded(<ProfileIdentity />);
        await u.clear(screen.getByLabelText("Full name"));
        await u.tab();
        expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
    });

    it("saves a name change to the account only", async () => {
        updateAccount.mockResolvedValue({ name: "Renamed User", role: "Engineer" });
        const { store } = renderLoaded(<ProfileIdentity />);
        await u.clear(screen.getByLabelText("Full name"));
        await u.type(screen.getByLabelText("Full name"), "Renamed User");
        settle();
        expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
        await u.click(save());

        await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Personal details saved."));
        expect(updateAccount).toHaveBeenCalledWith({ name: "Renamed User" });
        expect(updateProfile).not.toHaveBeenCalled();
        expect(createProfile).not.toHaveBeenCalled();
        expect(store.getState().auth.user.name).toBe("Renamed User");
        expect(save()).toBeDisabled();
    });

    it("saves a phone change to the profile only, even before the debounce fires", async () => {
        updateProfile.mockResolvedValue({});
        renderLoaded(<ProfileIdentity />);
        await u.clear(screen.getByLabelText("Phone"));
        await u.type(screen.getByLabelText("Phone"), "555 010 9999");
        settle();
        // A second edit still inside the debounce window must be part of this save.
        await u.type(screen.getByLabelText(/^Location/), " East");
        await u.click(save());

        await waitFor(() => expect(updateProfile).toHaveBeenCalled());
        expect(updateProfile).toHaveBeenCalledWith({ phone: "555 010 9999", location: "Springfield East" });
        expect(updateAccount).not.toHaveBeenCalled();
    });

    it("patches an existing profile rather than creating it again", async () => {
        updateProfile.mockResolvedValue({});
        renderLoaded(<ProfileIdentity />, aggregate({ profile: { ...aggregate().profile, headline: "" } }));
        await u.type(screen.getByLabelText(/^Headline/), "New headline");
        settle();
        await u.click(save());
        await waitFor(() => expect(updateProfile).toHaveBeenCalledWith({ headline: "New headline" }));
        expect(createProfile).not.toHaveBeenCalled();
    });

    it("sends the whole body when no profile row exists yet", async () => {
        createProfile.mockResolvedValue({});
        const data = aggregate({ profile: null });
        renderLoaded(<ProfileIdentity />, data);
        await u.type(screen.getByLabelText("Phone"), "555 010 0000");
        await u.type(screen.getByLabelText(/^Location/), "Springfield");
        settle();
        await u.click(save());
        await waitFor(() => expect(createProfile).toHaveBeenCalled());
        expect(createProfile).toHaveBeenCalledWith({
            headline: null,
            phone: "555 010 0000",
            location: "Springfield",
            summary: null,
            links: [],
            languages: [],
        });
        expect(updateProfile).not.toHaveBeenCalled();
    });

    it("blocks the save while a field is invalid", async () => {
        renderLoaded(<ProfileIdentity />);
        await u.clear(screen.getByLabelText("Phone"));
        await u.type(screen.getByLabelText("Phone"), "12");
        settle();
        await u.click(save());
        expect(await screen.findByText("Enter a valid phone number.")).toBeInTheDocument();
        expect(updateProfile).not.toHaveBeenCalled();
    });

    it("shows the server's reason when the save fails", async () => {
        updateProfile.mockRejectedValue(new ApiError("phone: too long", { status: 422 }));
        renderLoaded(<ProfileIdentity />);
        await u.type(screen.getByLabelText("Phone"), "1");
        settle();
        await u.click(save());
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("phone: too long"));
        expect(save()).toBeEnabled();
    });

    it("adds a language and refuses a duplicate", async () => {
        renderLoaded(<ProfileIdentity />, aggregate({ profile: { ...aggregate().profile, languages: [{ name: "English", level: "native" }] } }));
        const box = screen.getByPlaceholderText("Add a language, e.g. German");
        await u.type(box, "english");
        expect(screen.getByText("english is already listed.")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Add" })).toBeDisabled();
        await u.clear(box);
        await u.type(box, "German{Enter}");
        expect(screen.getByLabelText("German level")).toHaveValue("professional");
        expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    });
});

describe("EducationSection", () => {
    it("validates required fields and the year format", async () => {
        renderLoaded(<EducationSection />);
        expect(screen.getByText(/No education yet/)).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "Add" }));
        const dialog = screen.getByRole("dialog", { name: "Add education" });
        await userEvent.type(within(dialog).getAllByPlaceholderText("2014")[0], "14");
        await userEvent.click(within(dialog).getByRole("button", { name: "Add education" }));
        expect(await within(dialog).findByText("Enter the degree or qualification.")).toBeInTheDocument();
        expect(within(dialog).getByText("Enter the institution.")).toBeInTheDocument();
        expect(within(dialog).getByText("Use a four-digit year.")).toBeInTheDocument();
        expect(addEducation).not.toHaveBeenCalled();
    });

    it("adds an entry, joining month and year", async () => {
        addEducation.mockImplementation(async (body) => ({ id: "e1", ...body }));
        renderLoaded(<EducationSection />);
        await userEvent.click(screen.getByRole("button", { name: "Add" }));
        const dialog = screen.getByRole("dialog", { name: "Add education" });
        await userEvent.type(within(dialog).getByLabelText("Degree"), "BSc Computing");
        await userEvent.type(within(dialog).getByLabelText("Institution"), "Example University");
        const [startMonth] = within(dialog).getAllByRole("combobox");
        await userEvent.selectOptions(startMonth, "Sep");
        await userEvent.type(within(dialog).getByPlaceholderText("2014"), "2010");
        await userEvent.type(within(dialog).getByPlaceholderText("2018"), "2014");
        await userEvent.click(within(dialog).getByRole("button", { name: "Add education" }));

        await waitFor(() =>
            expect(addEducation).toHaveBeenCalledWith({
                degree: "BSc Computing",
                institution: "Example University",
                location: "",
                start: "Sep 2010",
                end: "2014",
            })
        );
        expect(await screen.findByRole("heading", { name: "BSc Computing" })).toBeInTheDocument();
        expect(toast.success).toHaveBeenCalledWith("Education saved.");
        expect(screen.queryByRole("dialog")).toBeNull();
    });

    it("edits an entry with its values prefilled", async () => {
        updateEducation.mockImplementation(async (id, body) => ({ id, ...body }));
        renderLoaded(
            <EducationSection />,
            aggregate({ education: [{ id: "e1", degree: "BSc", institution: "Example University", location: "", start: "2010", end: "2014" }] })
        );
        await userEvent.click(screen.getByRole("button", { name: "Edit" }));
        const dialog = screen.getByRole("dialog", { name: "Edit education" });
        expect(within(dialog).getByLabelText("Degree")).toHaveValue("BSc");
        await userEvent.type(within(dialog).getByLabelText("Degree"), " Hons");
        await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
        await waitFor(() => expect(updateEducation).toHaveBeenCalledWith("e1", expect.objectContaining({ degree: "BSc Hons", start: "2010" })));
        expect(await screen.findByRole("heading", { name: "BSc Hons" })).toBeInTheDocument();
    });

    it("keeps the dialog open and shows why a save failed", async () => {
        addEducation.mockRejectedValue(new ApiError("Database unavailable", { status: 500 }));
        renderLoaded(<EducationSection />);
        await userEvent.click(screen.getByRole("button", { name: "Add" }));
        await userEvent.type(screen.getByLabelText("Degree"), "BSc");
        await userEvent.type(screen.getByLabelText("Institution"), "Example University");
        await userEvent.click(screen.getByRole("button", { name: "Add education" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Database unavailable"));
        expect(screen.getByRole("dialog", { name: "Add education" })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Add education" })).toBeEnabled();
    });
});

describe("CertificationsSection", () => {
    it("requires a name and issuer, then saves", async () => {
        addCertification.mockImplementation(async (body) => ({ id: "c1", ...body }));
        renderLoaded(<CertificationsSection />);
        await userEvent.click(screen.getByRole("button", { name: /Add/ }));
        const dialog = screen.getByRole("dialog", { name: "Add certification" });
        await userEvent.click(within(dialog).getByRole("button", { name: "Add certification" }));
        expect(await within(dialog).findByText("Enter the certification name.")).toBeInTheDocument();
        expect(within(dialog).getByText("Enter the issuer.")).toBeInTheDocument();

        await userEvent.type(within(dialog).getByLabelText(/^Certification/), "Cloud Practitioner");
        await userEvent.type(within(dialog).getByLabelText(/^Issuer/), "Example Cloud");
        await userEvent.click(within(dialog).getByRole("button", { name: "Add certification" }));
        await waitFor(() =>
            expect(addCertification).toHaveBeenCalledWith({ name: "Cloud Practitioner", issuer: "Example Cloud", year: "" })
        );
        expect(await screen.findByText("Cloud Practitioner")).toBeInTheDocument();
    });
});

describe("SkillsSection", () => {
    const groups = [{ id: "s1", name: "Languages", items: ["Python"] }];

    it("refuses a duplicate group name", async () => {
        renderLoaded(<SkillsSection />, aggregate({ skill: groups }));
        await userEvent.click(screen.getByRole("button", { name: "Group" }));
        const dialog = screen.getByRole("dialog", { name: "Add skill group" });
        await userEvent.type(within(dialog).getByLabelText("Group name"), "Languages");
        await userEvent.click(within(dialog).getByRole("button", { name: "Add group" }));
        expect(await within(dialog).findByText("That group already exists.")).toBeInTheDocument();
        expect(addSkill).not.toHaveBeenCalled();
    });

    it("adds a group with no items", async () => {
        addSkill.mockImplementation(async (body) => ({ id: "s2", ...body }));
        renderLoaded(<SkillsSection />, aggregate({ skill: groups }));
        await userEvent.click(screen.getByRole("button", { name: "Group" }));
        await userEvent.type(screen.getByLabelText("Group name"), "  Data  ");
        await userEvent.click(screen.getByRole("button", { name: "Add group" }));
        await waitFor(() => expect(addSkill).toHaveBeenCalledWith({ name: "Data", items: [] }));
        expect(await screen.findByText("Data")).toBeInTheDocument();
    });

    it("saves a new skill into its group", async () => {
        updateSkill.mockImplementation(async (id, body) => ({ id, ...body }));
        renderLoaded(<SkillsSection />, aggregate({ skill: groups }));
        await userEvent.click(screen.getByRole("button", { name: "+ add" }));
        await userEvent.type(screen.getByPlaceholderText("Skill"), "Go{Enter}");
        await waitFor(() => expect(updateSkill).toHaveBeenCalledWith("s1", { name: "Languages", items: ["Python", "Go"] }));
        expect(await screen.findByText("Go")).toBeInTheDocument();
    });
});
