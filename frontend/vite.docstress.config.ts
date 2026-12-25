import react from "@vitejs/plugin-react";
import { rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";

// public/ is shared with the legacy app; its demo data and icon are not used here.
const LEGACY_PUBLIC = ["demo", "favicon.svg"];

function dropLegacyPublicFiles(outDir: string): Plugin {
  return {
    name: "docstress-drop-legacy-public-files",
    apply: "build",
    closeBundle() {
      for (const name of LEGACY_PUBLIC) {
        rmSync(fileURLToPath(new URL(`./${outDir}/${name}`, import.meta.url)), {
          recursive: true,
          force: true,
        });
      }
    },
  };
}

// Content-Security-Policy of the built page (not the dev server, whose React preamble is inline).
// Scripts come only from the page itself and from the pinned Pyodide release on jsDelivr; fetch
// stays open to http(s) because an HTTP target can be any test instance the user names.
const CSP = [
  "default-src 'self'",
  "script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval'",
  "worker-src 'self'",
  "connect-src 'self' https: http:",
  "img-src 'self' data: blob:",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'none'",
].join("; ");

function contentSecurityPolicy(): Plugin {
  return {
    name: "docstress-content-security-policy",
    apply: "build",
    transformIndexHtml: (html) =>
      html.replace(
        "<meta charset=\"UTF-8\" />",
        `<meta charset="UTF-8" />\n    <meta http-equiv="Content-Security-Policy" content="${CSP}" />`,
      ),
  };
}

// The DocStress UI: a separate entry (docstress.html) and output folder, so the legacy
// GroundedAI app and its live demo are not touched by it. The browser build (Python in the page)
// has its own folder, so it never replaces the one `docstress ui` serves.
export default defineConfig(({ mode }) => {
  const outDir =
    mode === "docstress-browser" ? "dist-docstress-browser" : "dist-docstress";
  return {
    base: "./",
    plugins: [react(), contentSecurityPolicy(), dropLegacyPublicFiles(outDir)],
    server: {
      port: 5174,
      proxy: { "/api": "http://127.0.0.1:8770" },
    },
    build: {
      outDir,
      emptyOutDir: true,
      sourcemap: false,
      rollupOptions: {
        input: {
          docstress: fileURLToPath(
            new URL("./docstress.html", import.meta.url),
          ),
        },
      },
    },
    worker: { format: "es" as const },
  };
});
