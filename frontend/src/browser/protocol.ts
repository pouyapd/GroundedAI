/** Messages between the page and the Web Worker that runs GroundedAI in Pyodide. */

/** The application's data directory in the worker (database and stored files). It is mounted
 * on IndexedDB, whose database Emscripten names after the mount point. */
export const DATA_DIR = "/data";
export const STORED_DATA_DATABASE = DATA_DIR;

export interface RuntimeManifest {
  pyodide: { version: string; index_url: string; python: string };
  packages: string[];
  wheels: string[];
  samples: string[];
}

export type ChatMessage = { role: "system" | "user" | "assistant"; content: string };

export interface PreparedQuery {
  generate: boolean;
  messages?: ChatMessage[];
  temperature?: number;
  max_tokens?: number;
  seed?: number;
}

export interface WireResponse {
  status: number;
  headers: [string, string][];
  body: Uint8Array;
}

export type WorkerRequest =
  | { id: number; kind: "init"; runtimeUrl: string; persist?: boolean }
  | {
      id: number;
      kind: "fetch";
      method: string;
      path: string;
      headers: [string, string][];
      body?: Uint8Array;
    }
  | { id: number; kind: "prepare"; body: string }
  | { id: number; kind: "answer"; body: string; reply?: string }
  | { id: number; kind: "select"; generator: "extractive" | "webllm"; model?: string }
  /** Keep the data directory in IndexedDB from now on (saved at once), or stop saving it. */
  | { id: number; kind: "persist"; on: boolean };

export type WorkerMessage =
  | { kind: "progress"; stage: string }
  /** After each attempt to save the data directory to IndexedDB. */
  | { kind: "storage"; saved: boolean; detail: string }
  | { kind: "result"; id: number; result: unknown }
  | { kind: "failure"; id: number; error: string };
