import { act } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useRefreshStatus } from "@/hooks/useStatus";
import { getStatus } from "@/services";
import { STATUS, renderHookWithStore } from "../render";

vi.mock("@/services", async (importOriginal) => ({ ...(await importOriginal()), getStatus: vi.fn() }));

describe("useRefreshStatus", () => {
    it("loads the status into the store", async () => {
        getStatus.mockResolvedValue({ ...STATUS, badges: { ...STATUS.badges, pending: 4 } });
        const { result, store } = renderHookWithStore(() => useRefreshStatus());
        await act(() => result.current());
        expect(store.getState().status.badges.pending).toBe(4);
        expect(store.getState().status.syncedAt).not.toBeNull();
    });

    it("keeps the last numbers when the API is unreachable", async () => {
        getStatus.mockResolvedValue(null);
        const { result, store } = renderHookWithStore(() => useRefreshStatus(), {
            status: { badges: { ...STATUS.badges, pending: 2 } },
        });
        await act(() => result.current());
        expect(store.getState().status.badges.pending).toBe(2);
    });
});
