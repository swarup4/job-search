import { createSlice } from "@reduxjs/toolkit";

export const initialState = { run: null, timeline: {}, error: null, watching: true };

/**
 * The processing run every page and the sidebar show. `EnrichmentProvider` follows it and
 * is the only writer; Redis on the AI tier keeps the run itself, so a refresh reads it back.
 */
const processingSlice = createSlice({
    name: "processing",
    initialState,
    reducers: {
        processingChanged: (_state, { payload }) => payload,
        processingCleared: () => initialState,
    },
});

export const { processingChanged, processingCleared } = processingSlice.actions;

export default processingSlice.reducer;
