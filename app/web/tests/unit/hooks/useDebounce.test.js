import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DEBOUNCE_MS, useDebounce } from "@/hooks/useDebounce";

describe("useDebounce", () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it("waits two seconds by default", () => {
        expect(DEBOUNCE_MS).toBe(2000);
        const fn = vi.fn();
        const { result } = renderHook(() => useDebounce());
        act(() => result.current.schedule("name", fn));
        act(() => vi.advanceTimersByTime(1999));
        expect(fn).not.toHaveBeenCalled();
        act(() => vi.advanceTimersByTime(1));
        expect(fn).toHaveBeenCalledTimes(1);
    });

    it("restarts the wait on every schedule", () => {
        const fn = vi.fn();
        const { result } = renderHook(() => useDebounce(100));
        act(() => result.current.schedule("a", fn));
        act(() => vi.advanceTimersByTime(80));
        act(() => result.current.schedule("a", fn));
        act(() => vi.advanceTimersByTime(80));
        expect(fn).not.toHaveBeenCalled();
        act(() => vi.advanceTimersByTime(20));
        expect(fn).toHaveBeenCalledTimes(1);
    });

    it("replaces a pending call on the same key, keeping only the latest", () => {
        const first = vi.fn();
        const second = vi.fn();
        const { result } = renderHook(() => useDebounce(100));
        act(() => {
            result.current.schedule("name", first);
            result.current.schedule("name", second);
        });
        act(() => vi.advanceTimersByTime(100));
        expect(first).not.toHaveBeenCalled();
        expect(second).toHaveBeenCalledTimes(1);
    });

    it("keeps pending calls on different keys, so switching fields drops nothing", () => {
        const name = vi.fn();
        const phone = vi.fn();
        const { result } = renderHook(() => useDebounce(100));
        act(() => {
            result.current.schedule("name", name);
            result.current.schedule("phone", phone);
        });
        act(() => vi.advanceTimersByTime(100));
        expect(name).toHaveBeenCalledTimes(1);
        expect(phone).toHaveBeenCalledTimes(1);
    });

    it("flush runs everything pending at once and cancels the timer", () => {
        const fn = vi.fn();
        const { result } = renderHook(() => useDebounce(100));
        act(() => result.current.schedule("a", fn));
        act(() => result.current.flush());
        expect(fn).toHaveBeenCalledTimes(1);
        act(() => vi.advanceTimersByTime(500));
        expect(fn).toHaveBeenCalledTimes(1);
    });

    it("flush with nothing pending is a no-op", () => {
        const { result } = renderHook(() => useDebounce(100));
        expect(() => act(() => result.current.flush())).not.toThrow();
    });

    it("a callback that schedules again is queued for the next round, not run in the same flush", () => {
        const later = vi.fn();
        const { result } = renderHook(() => useDebounce(100));
        act(() => result.current.schedule("a", () => result.current.schedule("a", later)));
        act(() => result.current.flush());
        expect(later).not.toHaveBeenCalled();
        act(() => vi.advanceTimersByTime(100));
        expect(later).toHaveBeenCalledTimes(1);
    });

    it("runs what is pending on unmount", () => {
        const fn = vi.fn();
        const { result, unmount } = renderHook(() => useDebounce(100));
        act(() => result.current.schedule("a", fn));
        unmount();
        expect(fn).toHaveBeenCalledTimes(1);
    });

    it("returns stable functions across renders", () => {
        const { result, rerender } = renderHook(() => useDebounce(100));
        const { schedule, flush } = result.current;
        rerender();
        expect(result.current.schedule).toBe(schedule);
        expect(result.current.flush).toBe(flush);
    });
});
