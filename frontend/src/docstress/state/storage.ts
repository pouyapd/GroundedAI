/**
 * Saved runs in this browser (IndexedDB). Reports never leave the machine. Without IndexedDB
 * (private windows, tests) runs simply live for the session.
 */
import type { Report } from "../types";

const DB = "docstress";
const STORE = "runs";

export interface StoredRun {
  id: string;
  label: string;
  source: "browser" | "local" | "file";
  createdAt: string; // ISO time
  durationMs: number | null;
  request: Record<string, unknown> | null;
  report: Report;
}

function open(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    const request = indexedDB.open(DB, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => resolve(null);
    request.onblocked = () => resolve(null);
  });
}

function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("IndexedDB request failed"));
  });
}

export async function loadRuns(): Promise<StoredRun[]> {
  const db = await open();
  if (!db) return [];
  try {
    const runs = await done(db.transaction(STORE).objectStore(STORE).getAll() as IDBRequest<StoredRun[]>);
    return runs.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  } catch {
    return [];
  } finally {
    db.close();
  }
}

export async function saveRun(run: StoredRun): Promise<boolean> {
  const db = await open();
  if (!db) return false;
  try {
    await done(db.transaction(STORE, "readwrite").objectStore(STORE).put(run));
    return true;
  } catch {
    return false;
  } finally {
    db.close();
  }
}

export async function deleteRun(id: string): Promise<void> {
  const db = await open();
  if (!db) return;
  try {
    await done(db.transaction(STORE, "readwrite").objectStore(STORE).delete(id));
  } finally {
    db.close();
  }
}

export async function clearRuns(): Promise<void> {
  const db = await open();
  if (!db) return;
  try {
    await done(db.transaction(STORE, "readwrite").objectStore(STORE).clear());
  } finally {
    db.close();
  }
}

export const MAX_SAVED_RUNS = 10;
