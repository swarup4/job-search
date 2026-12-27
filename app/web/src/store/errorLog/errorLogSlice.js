import { createSlice } from "@reduxjs/toolkit";

const KEEP = 200;

/**
 * The error log the header shows. Read from the server once per page refresh (and on the
 * drawer's Refresh); between reads, this tab's own failures are added as they happen.
 */
const errorLogSlice = createSlice({
    name: "errorLog",
    // Null until the first read or the first failure.
    initialState: { entries: null },
    reducers: {
        errorLogLoaded(state, { payload }) {
            // A failure whose save was still on its way when the log was read, or never arrived.
            const stored = new Set(payload.map((entry) => entry.id));
            const unsaved = (state.entries ?? []).filter((entry) => entry.reported && !stored.has(entry.id));
            state.entries = [...unsaved, ...payload];
        },
        errorAdded(state, { payload }) {
            state.entries = [payload, ...(state.entries ?? [])].slice(0, KEEP);
        },
        errorLogCleared(state) {
            state.entries = [];
        },
    },
});

export const { errorLogLoaded, errorAdded, errorLogCleared } = errorLogSlice.actions;

export default errorLogSlice.reducer;
