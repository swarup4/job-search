import { describe, expect, it } from "vitest";

import reducer, {
    certificationAdded,
    certificationUpdated,
    educationAdded,
    educationUpdated,
    identityChanged,
    languageAdded,
    languageLevelChanged,
    languageRemoved,
    linkAdded,
    linkChanged,
    linkRemoved,
    profileFailed,
    profileLoaded,
    profileLoading,
    profileReload,
    profileSaved,
    roleAdded,
    roleUpdated,
    selectAccountChanges,
    selectCertifications,
    selectDirty,
    selectEducation,
    selectExperience,
    selectIdentity,
    selectLoadError,
    selectProfileChanges,
    selectProfileExists,
    selectProfilePayload,
    selectRole,
    selectSkillCount,
    selectSkillGroups,
    selectStatus,
    skillGroupAdded,
    skillGroupUpdated,
} from "@/store/profile/profileSlice";
import { signedOut } from "@/store/auth/authSlice";

const response = {
    name: "Test User",
    email: "user@example.com",
    role: "Engineer",
    profile: {
        headline: "Builds things",
        phone: "555 0100",
        location: null,
        summary: "Summary",
        links: [{ label: "GitHub", value: "https://example.com/u" }],
        languages: [{ name: "English", level: "native" }],
    },
    work: [{ id: "w1", title: "Engineer", company: "Example Corp" }],
    education: [{ id: "e1", degree: "BSc" }],
    skill: [
        { id: "s1", name: "Languages", items: ["Python", "Go"] },
        { id: "s2", name: "Data", items: ["MongoDB"] },
    ],
    certification: [{ id: "c1", name: "Cert" }],
};

const run = (...actions) => actions.reduce((state, action) => reducer(state, action), undefined);
const wrap = (profile) => ({ profile });
const loaded = () => run(profileLoaded(response));

describe("profileSlice loading", () => {
    it("starts idle and empty", () => {
        const state = run({ type: "@@init" });
        expect(state.status).toBe("idle");
        expect(state.exists).toBe(false);
        expect(state.saved).toBeNull();
        expect(state.experience).toEqual([]);
    });

    it("moves through loading, error and back to idle", () => {
        let state = run(profileLoading());
        expect(selectStatus(wrap(state))).toBe("loading");
        state = reducer(state, profileFailed("API down"));
        expect(selectStatus(wrap(state))).toBe("error");
        expect(selectLoadError(wrap(state))).toBe("API down");
        state = reducer(state, profileReload());
        expect(state.status).toBe("idle");
        expect(state.error).toBeNull();
    });

    it("spreads the aggregated response into identity and lists", () => {
        const state = loaded();
        expect(state.status).toBe("ready");
        expect(selectProfileExists(wrap(state))).toBe(true);
        expect(selectIdentity(wrap(state))).toEqual({
            name: "Test User",
            email: "user@example.com",
            role: "Engineer",
            headline: "Builds things",
            phone: "555 0100",
            location: "",
            summary: "Summary",
            links: [{ label: "GitHub", value: "https://example.com/u" }],
            languages: [{ name: "English", level: "native" }],
        });
        expect(selectExperience(wrap(state))).toEqual(response.work);
        expect(selectEducation(wrap(state))).toEqual(response.education);
        expect(selectSkillGroups(wrap(state))).toEqual(response.skill);
        expect(selectCertifications(wrap(state))).toEqual(response.certification);
        expect(selectSkillCount(wrap(state))).toBe(3);
        expect(selectRole(wrap(state))).toBe("Engineer");
        expect(selectDirty(wrap(state))).toBe(false);
    });

    it("handles a profile that does not exist yet, with null lists", () => {
        const state = run(
            profileLoaded({ name: "Test User", email: "user@example.com", role: null, profile: null })
        );
        expect(state.exists).toBe(false);
        expect(state.identity).toMatchObject({ role: "", headline: "", links: [], languages: [] });
        expect(state.experience).toEqual([]);
        expect(state.skillGroups).toEqual([]);
        expect(selectSkillCount(wrap(state))).toBe(0);
    });
});

describe("profileSlice identity edits", () => {
    it("identityChanged sets one field and marks dirty", () => {
        const state = reducer(loaded(), identityChanged({ field: "headline", value: "New" }));
        expect(state.identity.headline).toBe("New");
        expect(selectDirty(wrap(state))).toBe(true);
    });

    it("an edit undone is not dirty", () => {
        const state = run(
            profileLoaded(response),
            identityChanged({ field: "phone", value: "999" }),
            identityChanged({ field: "phone", value: "555 0100" })
        );
        expect(selectDirty(wrap(state))).toBe(false);
    });

    it("link actions add, edit and remove", () => {
        let state = reducer(loaded(), linkAdded("Portfolio"));
        expect(state.identity.links).toEqual([
            { label: "GitHub", value: "https://example.com/u" },
            { label: "Portfolio", value: "" },
        ]);
        state = reducer(state, linkChanged({ index: 1, value: "https://example.com/p" }));
        expect(state.identity.links[1].value).toBe("https://example.com/p");
        state = reducer(state, linkChanged({ index: 9, value: "ignored" }));
        expect(state.identity.links).toHaveLength(2);
        state = reducer(state, linkRemoved(0));
        expect(state.identity.links).toEqual([{ label: "Portfolio", value: "https://example.com/p" }]);
    });

    it("language actions add, change level and remove", () => {
        let state = reducer(loaded(), languageAdded({ name: "German", level: "basic" }));
        state = reducer(state, languageLevelChanged({ index: 1, level: "fluent" }));
        expect(state.identity.languages[1]).toEqual({ name: "German", level: "fluent" });
        state = reducer(state, languageLevelChanged({ index: 5, level: "x" }));
        state = reducer(state, languageRemoved(0));
        expect(state.identity.languages).toEqual([{ name: "German", level: "fluent" }]);
    });

    it("the saved snapshot is not mutated by later list edits", () => {
        const state = reducer(loaded(), linkChanged({ index: 0, value: "changed" }));
        expect(state.saved.links[0].value).toBe("https://example.com/u");
    });
});

describe("profileSlice change selectors", () => {
    it("are null before anything is loaded", () => {
        const state = run({ type: "@@init" });
        expect(selectAccountChanges(wrap(state))).toBeNull();
        expect(selectProfileChanges(wrap(state))).toBeNull();
        expect(selectDirty(wrap(state))).toBe(false);
    });

    it("are null when nothing moved", () => {
        expect(selectAccountChanges(wrap(loaded()))).toBeNull();
        expect(selectProfileChanges(wrap(loaded()))).toBeNull();
    });

    it("send name and role to the account, and only those that moved", () => {
        const state = reducer(loaded(), identityChanged({ field: "role", value: "Lead" }));
        expect(selectAccountChanges(wrap(state))).toEqual({ role: "Lead" });
        expect(selectProfileChanges(wrap(state))).toBeNull();
    });

    it("send profile fields to the profile, lists whole", () => {
        let state = reducer(loaded(), identityChanged({ field: "phone", value: "555 0199" }));
        state = reducer(state, languageAdded({ name: "German", level: "basic" }));
        expect(selectAccountChanges(wrap(state))).toBeNull();
        expect(selectProfileChanges(wrap(state))).toEqual({
            phone: "555 0199",
            languages: [
                { name: "English", level: "native" },
                { name: "German", level: "basic" },
            ],
        });
    });

    it("never include email, which the account owns and this form does not change", () => {
        const state = reducer(loaded(), identityChanged({ field: "email", value: "other@example.com" }));
        expect(selectAccountChanges(wrap(state))).toBeNull();
        expect(selectProfileChanges(wrap(state))).toBeNull();
        expect(selectDirty(wrap(state))).toBe(false);
    });

    it("profileSaved makes the current values the baseline", () => {
        let state = reducer(loaded(), identityChanged({ field: "headline", value: "New" }));
        state = reducer(state, profileSaved());
        expect(selectDirty(wrap(state))).toBe(false);
        expect(state.exists).toBe(true);
    });

    it("profileSaved creates the row for a first-time profile", () => {
        const state = run(profileLoaded({ ...response, profile: null }), profileSaved());
        expect(state.exists).toBe(true);
    });

    it("selectProfilePayload builds the create body with nulls for blanks", () => {
        const state = reducer(loaded(), identityChanged({ field: "summary", value: "" }));
        expect(selectProfilePayload(wrap(state))).toEqual({
            headline: "Builds things",
            phone: "555 0100",
            location: null,
            summary: null,
            links: [{ label: "GitHub", value: "https://example.com/u" }],
            languages: [{ name: "English", level: "native" }],
        });
    });
});

describe("profileSlice list sections", () => {
    it.each([
        ["experience", roleAdded, roleUpdated, { id: "w2", title: "Intern" }, "w1", { title: "Senior Engineer" }],
        ["education", educationAdded, educationUpdated, { id: "e2", degree: "MSc" }, "e1", { degree: "BEng" }],
        ["certifications", certificationAdded, certificationUpdated, { id: "c2", name: "Other" }, "c1", { name: "Renamed" }],
        ["skillGroups", skillGroupAdded, skillGroupUpdated, { id: "s3", name: "Cloud", items: [] }, "s1", { items: ["Rust"] }],
    ])("%s append the stored entry and patch by id", (list, added, updated, entry, id, changes) => {
        let state = reducer(loaded(), added(entry));
        expect(state[list].at(-1)).toEqual(entry);
        state = reducer(state, updated({ id, changes }));
        expect(state[list].find((e) => e.id === id)).toMatchObject(changes);
        const before = JSON.stringify(state[list]);
        state = reducer(state, updated({ id: "missing", changes }));
        expect(JSON.stringify(state[list])).toBe(before);
    });

    it("list edits never make the personal details dirty", () => {
        const state = reducer(loaded(), roleAdded({ id: "w2", title: "Intern" }));
        expect(selectDirty(wrap(state))).toBe(false);
    });
});

describe("profileSlice sign-out", () => {
    it("resets so the next account never sees or saves over these details", () => {
        expect(reducer(loaded(), signedOut())).toEqual(run({ type: "@@init" }));
    });
});
