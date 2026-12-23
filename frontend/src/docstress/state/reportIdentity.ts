/**
 * Identity of a report by its content, so opening the same report twice does not list it twice.
 * Two reports are the same when their JSON serialisation is identical (same results, same run
 * record); the file name does not matter.
 */
import type { Report } from "../types";

const cache = new WeakMap<Report, string>();

/** Two independent 32-bit FNV-1a hashes and the length: a short key for one serialisation. */
function fingerprintOf(text: string): string {
  let a = 0x811c9dc5;
  let b = 0x01000193 ^ 0x5bd1e995;
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193);
    b = Math.imul(b ^ c, 0x01000193) ^ (b >>> 15);
  }
  return `${text.length}:${(a >>> 0).toString(16)}:${(b >>> 0).toString(16)}`;
}

export function reportFingerprint(report: Report): string {
  let key = cache.get(report);
  if (key === undefined) {
    key = fingerprintOf(JSON.stringify(report));
    cache.set(report, key);
  }
  return key;
}

export function sameReport(a: Report, b: Report): boolean {
  return a === b || reportFingerprint(a) === reportFingerprint(b);
}
