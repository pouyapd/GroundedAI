import interLatin from "@fontsource-variable/inter/files/inter-latin-wght-normal.woff2?url";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { detectLocal, type Backend } from "./backend";
import { applyTheme } from "./state/preferences";
import "./docstress.css";

const root = document.getElementById("root");
if (!root) throw new Error("missing #root element");

// Apply the saved theme before the first paint (dark unless the user chose otherwise).
try {
  const saved = window.localStorage.getItem("docstress.theme");
  applyTheme(saved === "light" || saved === "system" ? saved : "dark");
} catch {
  applyTheme("dark");
}

// Inter, bundled with the page (Latin subset, variable weight); the system font is the fallback.
if (typeof FontFace === "function" && document.fonts) {
  const inter = new FontFace("Inter Variable", `url(${interLatin}) format("woff2")`, {
    weight: "100 900",
    display: "swap",
    unicodeRange: "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2190-2199, U+2212, U+2215, U+FEFF, U+FFFD",
  });
  inter.load().then(
    (face) => document.fonts.add(face),
    () => undefined,
  );
}

/** The browser build runs DocStress in a worker; otherwise use a local server if one answers. */
async function chooseBackend(): Promise<Backend | null> {
  if (import.meta.env.VITE_DOCSTRESS_MODE === "browser") {
    const { BrowserBackend } = await import("./browserBackend");
    return new BrowserBackend(new URL("./runtime/", window.location.href).href);
  }
  return detectLocal();
}

// One precomputed sample report per built-in suite (scripts/build_docstress_sample.py).
const samples = (import.meta.env.VITE_DOCSTRESS_SAMPLES as string | undefined) ?? "./docstress-samples/";

chooseBackend().then((backend) =>
  createRoot(root).render(
    <StrictMode>
      <App backend={backend} samplesUrl={samples} catalogUrl="./docstress-catalog.json" />
    </StrictMode>,
  ),
);
