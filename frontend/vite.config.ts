import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// `base: "./"` keeps asset paths relative so the same build works when served by
// FastAPI at "/" and from a GitHub Pages sub-path.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // One jsdom per file is slow to start; with a worker per core the start-ups compete and
    // tests hit the 5 s timeout at random (8 of 121 on a 2026-12-08 laptop run with 12
    // cores; 1 of 121 with 6 workers). With 3 workers all 121 passed in three runs, ~36 s each.
    maxWorkers: 3,
  },
});
