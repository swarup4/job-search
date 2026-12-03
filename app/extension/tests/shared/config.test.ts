import { describe, expect, it } from "vitest";

import { AI_URL, API_URL, MAX_LINKS, MAX_MARKDOWN } from "@/shared/config";

describe("config", () => {
    it("takes the API and AI URLs from build-time defines, both on localhost (NFR-4)", () => {
        expect(API_URL).toBe("http://127.0.0.1:8000/api");
        expect(AI_URL).toBe("http://127.0.0.1:8001/api");
        for (const url of [API_URL, AI_URL]) {
            expect(new URL(url).hostname).toMatch(/^(127\.0\.0\.1|localhost)$/);
        }
    });

    it("bounds captures", () => {
        expect(MAX_MARKDOWN).toBe(400_000);
        expect(MAX_LINKS).toBe(200);
    });
});
