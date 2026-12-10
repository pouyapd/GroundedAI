import type { AnswerResponse, RetrievalMode } from "../api/types";
import type { SourceReview } from "./evidenceRecord";

/** The settings a displayed answer was produced with. */
export interface AskedWith {
  question: string;
  mode: RetrievalMode;
  topK: number;
  diagnostics: boolean;
  /** "all", or the id of the one document searched. */
  scope: string;
  scopeLabel: string;
}

/** One answer as it was given, with the reviewer's decisions on its quotes. */
export interface SavedAnswer {
  id: string;
  at: string;
  asked: AskedWith;
  response: AnswerResponse;
  reviews: Record<string, SourceReview>;
  reviewer: string;
}

const MAX_ANSWERS = 20;
const KEEP = "groundedai.keepAnswers";
const key = (tenant: string) => `groundedai.answers.${tenant}`;

/* Answers quote the documents, so by default they live only as long as the browser tab (session
 * storage): a reload loses nothing, and closing the tab leaves nothing behind. Keeping them on
 * this device is the user's choice. Each workspace has its own list. Nothing is sent anywhere. */

export function keepsAnswers(): boolean {
  try {
    return localStorage.getItem(KEEP) === "yes";
  } catch {
    return false;
  }
}

function store(keep: boolean): Storage {
  return keep ? localStorage : sessionStorage;
}

export function loadAnswers(tenant: string): SavedAnswer[] {
  try {
    const value: unknown = JSON.parse(store(keepsAnswers()).getItem(key(tenant)) ?? "[]");
    return Array.isArray(value)
      ? (value as SavedAnswer[]).filter((item) => item?.id && item.asked?.question && item.response?.status && item.reviews)
      : [];
  } catch {
    return [];
  }
}

/** Saves the newest answers; when the storage is full, the oldest go. Returns what was kept. */
export function saveAnswers(tenant: string, answers: SavedAnswer[]): SavedAnswer[] {
  let kept = answers.slice(0, MAX_ANSWERS);
  while (kept.length > 0) {
    try {
      store(keepsAnswers()).setItem(key(tenant), JSON.stringify(kept));
      return kept;
    } catch {
      kept = kept.slice(0, Math.floor(kept.length / 2));
    }
  }
  clearAnswers(tenant);
  return [];
}

export function clearAnswers(tenant: string): void {
  for (const keep of [true, false]) {
    try {
      store(keep).removeItem(key(tenant));
    } catch {
      // Storage is unavailable; there is nothing to clear.
    }
  }
}

/** Moves the list between the tab and the device, leaving no copy in the other place. */
export function setKeepsAnswers(tenant: string, keep: boolean, answers: SavedAnswer[]): void {
  clearAnswers(tenant);
  try {
    if (keep) localStorage.setItem(KEEP, "yes");
    else localStorage.removeItem(KEEP);
  } catch {
    // Without local storage the answers stay with the tab.
  }
  saveAnswers(tenant, answers);
}
