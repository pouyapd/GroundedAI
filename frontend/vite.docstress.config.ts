import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

// The DocStress UI: a separate entry (docstress.html) and output folder, so the legacy
// GroundedAI app and its live demo are not touched by it.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5174,
    proxy: { "/api": "http://127.0.0.1:8770" },
  },
  build: {
    outDir: "dist-docstress",
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: { input: { docstress: fileURLToPath(new URL("./docstress.html", import.meta.url)) } },
  },
  worker: { format: "es" },
});
