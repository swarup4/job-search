import { createSlice, current } from "@reduxjs/toolkit";

const emptyIdentity = {
    name: "",
    email: "",
    role: "",
    headline: "",
    phone: "",
    location: "",
    summary: "",
    links: [],
    languages: [],
};

const initialState = {
    status: "idle", // idle | loading | ready | error
    error: null,
    exists: false, // false until the first save creates the profile row
    identity: emptyIdentity,
    experience: [],
    education: [],
    certifications: [],
    skillGroups: [],
    saved: null, // identity as last persisted, so a save calls only the endpoint that changed
};

function updateEntry(list, { id, changes }) {
    const entry = list.find((item) => item.id === id);
    if (entry) Object.assign(entry, changes);
}

const profileSlice = createSlice({
    name: "profile",
    initialState,
    reducers: {
        profileReload(state) {
            state.status = "idle";
            state.error = null;
        },
        profileLoading(state) {
            state.status = "loading";
            state.error = null;
        },
        profileFailed(state, { payload }) {
            state.status = "error";
            state.error = payload;
        },

        profileLoaded(state, { payload }) {
            const { profile, work, education, skill, certification, name, email, role } = payload;
            const { headline, phone, location, summary, links, languages } = profile ?? emptyIdentity;
            const identity = { name, email, role, headline, phone, location, summary, links, languages };

            Object.assign(state, {
                status: "ready",
                error: null,
                exists: Boolean(profile),
                identity,
                saved: structuredClone(identity),
                experience: work ?? [],
                education: education ?? [],
                skillGroups: skill ?? [],
                certifications: certification ?? [],
            });
        },

        identityChanged(state, { payload: { field, value } }) {
            state.identity[field] = value;
        },
        linkChanged(state, { payload: { index, value } }) {
            const link = state.identity.links[index];
            if (link) link.value = value;
        },
        linkAdded(state, { payload }) {
            state.identity.links.push({ label: payload, value: "" });
        },
        linkRemoved(state, { payload }) {
            state.identity.links.splice(payload, 1);
        },
        languageAdded(state, { payload }) {
            state.identity.languages.push(payload);
        },
        languageLevelChanged(state, { payload: { index, level } }) {
            const language = state.identity.languages[index];
            if (language) language.level = level;
        },
        languageRemoved(state, { payload }) {
            state.identity.languages.splice(payload, 1);
        },

        // Entries arrive already saved, so the payload carries the server's id.
        roleAdded(state, { payload }) {
            state.experience.push(payload);
        },
        roleUpdated(state, { payload }) {
            updateEntry(state.experience, payload);
        },
        educationAdded(state, { payload }) {
            state.education.push(payload);
        },
        educationUpdated(state, { payload }) {
            updateEntry(state.education, payload);
        },
        certificationAdded(state, { payload }) {
            state.certifications.push(payload);
        },
        certificationUpdated(state, { payload }) {
            updateEntry(state.certifications, payload);
        },
        skillGroupAdded(state, { payload }) {
            state.skillGroups.push(payload);
        },
        skillGroupUpdated(state, { payload }) {
            updateEntry(state.skillGroups, payload);
        },

        profileSaved(state) {
            state.exists = true;
            state.saved = current(state.identity);
        },
        profileReset: () => initialState,
    },
});

export const {
    profileReload,
    profileLoading,
    profileLoaded,
    profileFailed,
    identityChanged,
    linkChanged,
    linkAdded,
    linkRemoved,
    languageAdded,
    languageLevelChanged,
    languageRemoved,
    roleAdded,
    roleUpdated,
    educationAdded,
    educationUpdated,
    certificationAdded,
    certificationUpdated,
    skillGroupAdded,
    skillGroupUpdated,
    profileSaved,
    profileReset,
} = profileSlice.actions;

export default profileSlice.reducer;
