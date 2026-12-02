import path from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const root = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
    plugins: [react()],
    resolve: {
        alias: { "@": path.join(root, "src") },
    },
    test: {
        environment: "jsdom",
        include: ["tests/unit/**/*.test.{js,jsx}"],
        setupFiles: ["tests/unit/setup.js"],
        css: false,
        clearMocks: true,
        restoreMocks: true,
        unstubEnvs: true,
        unstubGlobals: true,
    },
});
