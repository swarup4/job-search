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
    profileReset,
    profileSaved,
    roleAdded,
    roleUpdated,
    skillGroupAdded,
    skillGroupUpdated,
} from "@/store/profile/profileSlice";

// The server sends "" for every blank text field, never null.
const response = {
    name: "Test User",
    email: "user@example.com",
    role: "Engineer",
    profile: {
        headline: "Builds things",
        phone: "555 0100",
        location: "",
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
        expect(state.status).toBe("loading");
        state = reducer(state, profileFailed("API down"));
        expect(state.status).toBe("error");
        expect(state.error).toBe("API down");
        state = reducer(state, profileReload());
        expect(state.status).toBe("idle");
        expect(state.error).toBeNull();
    });

    it("spreads the aggregated response into identity and lists", () => {
        const state = loaded();
        expect(state.status).toBe("ready");
        expect(state.exists).toBe(true);
        expect(state.identity).toEqual({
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
        expect(state.saved).toEqual(state.identity);
        expect(state.experience).toEqual(response.work);
        expect(state.education).toEqual(response.education);
        expect(state.skillGroups).toEqual(response.skill);
        expect(state.certifications).toEqual(response.certification);
    });

    it("handles a profile that does not exist yet, with missing lists", () => {
        const state = run(profileLoaded({ name: "Test User", email: "user@example.com", role: "", profile: null }));
        expect(state.exists).toBe(false);
        expect(state.identity).toMatchObject({ role: "", headline: "", links: [], languages: [] });
        expect(state.experience).toEqual([]);
        expect(state.skillGroups).toEqual([]);
    });
});

describe("profileSlice identity edits", () => {
    it("identityChanged sets one field and leaves the saved copy alone", () => {
        const state = reducer(loaded(), identityChanged({ field: "headline", value: "New" }));
        expect(state.identity.headline).toBe("New");
        expect(state.saved.headline).toBe("Builds things");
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

    it("profileSaved makes the current values the baseline", () => {
        let state = reducer(loaded(), identityChanged({ field: "headline", value: "New" }));
        state = reducer(state, profileSaved());
        expect(state.saved).toEqual(state.identity);
        expect(state.exists).toBe(true);
    });

    it("profileSaved creates the row for a first-time profile", () => {
        const state = run(profileLoaded({ ...response, profile: null }), profileSaved());
        expect(state.exists).toBe(true);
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

    it("list edits never touch the personal details", () => {
        const state = reducer(loaded(), roleAdded({ id: "w2", title: "Intern" }));
        expect(state.identity).toEqual(state.saved);
    });
});

describe("profileSlice sign-out", () => {
    it("resets so the next account never sees or saves over these details", () => {
        expect(reducer(loaded(), profileReset())).toEqual(run({ type: "@@init" }));
    });
});
