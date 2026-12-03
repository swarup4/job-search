import { vi } from "vitest";

/** What the mocked next/navigation hands out; tests set these and assert on the router. */
export const router = { push: vi.fn(), replace: vi.fn(), back: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() };
export const navigation = { params: {}, search: "", pathname: "/" };
