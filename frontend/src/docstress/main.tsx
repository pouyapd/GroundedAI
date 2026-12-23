import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { detectLocal, type Backend } from "./backend";
import "./docstress.css";

const root = document.getElementById("root");
if (!root) throw new Error("missing #root element");

/** The browser build runs DocStress in a worker; otherwise use a local server if one answers. */
async function chooseBackend(): Promise<Backend | null> {
  if (import.meta.env.VITE_DOCSTRESS_MODE === "browser") {
    const { BrowserBackend } = await import("./browserBackend");
    return new BrowserBackend(new URL("./runtime/", window.location.href).href);
  }
  return detectLocal();
}

const sample = import.meta.env.VITE_DOCSTRESS_SAMPLE as string | undefined;

chooseBackend().then((backend) =>
  createRoot(root).render(
    <StrictMode>
      <App backend={backend} sampleUrl={sample} />
    </StrictMode>,
  ),
);
