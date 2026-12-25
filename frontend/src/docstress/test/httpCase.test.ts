/** Replaying an HTTP case names the confirmed URL; other cases send nothing extra. */
import { afterEach, describe, expect, it, vi } from "vitest";

import { LocalBackend, caseHttpUrl } from "../backend";

const httpCase = { target: { spec: { name: "http", options: { url: "http://127.0.0.1:8765" } } } };
const builtInCase = { target: { spec: { name: "naive", options: {} } } };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("HTTP case files", () => {
  it("finds the URL an HTTP case replays against", () => {
    expect(caseHttpUrl(httpCase)).toBe("http://127.0.0.1:8765");
    expect(caseHttpUrl(builtInCase)).toBeNull();
    expect(caseHttpUrl({})).toBeNull();
  });

  it("sends the confirmed URL with a replay, and nothing for other cases", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        return new Response(JSON.stringify({ reproduced: true, documents_identical: true, differences: [], diagnosis: {} }), {
          status: 200,
        });
      }),
    );
    const backend = new LocalBackend("");
    await backend.replay(httpCase, "http://127.0.0.1:8765");
    await backend.shrink(builtInCase);
    expect(calls).toEqual(["/api/replay?allow_url=http%3A%2F%2F127.0.0.1%3A8765", "/api/shrink"]);
  });
});
