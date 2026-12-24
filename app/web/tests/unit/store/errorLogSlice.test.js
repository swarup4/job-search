import { describe, expect, it } from "vitest";

import reducer, { errorAdded, errorLogCleared, errorLogLoaded } from "@/store/errorLog/errorLogSlice";

const own = (id) => ({ id, source: "web", message: id, reported: true });
const stored = (id) => ({ id, source: "web", message: id });
const ids = (state) => state.entries.map((entry) => entry.id);

describe("errorLogSlice", () => {
    it("adds a failure on top, before or after the first read", () => {
        const early = reducer(undefined, errorAdded(own("a")));
        expect(ids(early)).toEqual(["a"]);
        expect(ids(reducer(reducer(early, errorLogLoaded([stored("old")])), errorAdded(own("b"))))).toEqual(["b", "a", "old"]);
    });

    it("a read replaces the entries it holds and keeps only failures it has not got", () => {
        let state = reducer(undefined, errorAdded(own("saved")));
        state = reducer(state, errorAdded(own("unsaved")));
        state = reducer(state, errorAdded({ id: "shown-500", source: "server", message: "500" }));
        state = reducer(state, errorLogLoaded([stored("server-copy"), stored("saved")]));
        expect(ids(state)).toEqual(["unsaved", "server-copy", "saved"]);
    });

    it("keeps no more than 200 and clears to an empty list", () => {
        let state;
        for (let i = 0; i < 205; i++) state = reducer(state, errorAdded(own(String(i))));
        expect(state.entries).toHaveLength(200);
        expect(state.entries[0].id).toBe("204");
        expect(reducer(state, errorLogCleared()).entries).toEqual([]);
    });
});
