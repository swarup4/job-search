import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

export default defineConfig({
    resolve: {
        alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    define: {
        __API_URL__: JSON.stringify("http://127.0.0.1:8000/api"),
        __AI_URL__: JSON.stringify("http://127.0.0.1:8001/api"),
    },
    test: {
        environment: "jsdom",
        include: ["tests/**/*.test.{ts,tsx}"],
        setupFiles: ["tests/setup.ts"],
        restoreMocks: true,
        unstubGlobals: true,
    },
});
