import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";

import { pct } from "../format";
import type { Rate } from "../types";

/** Width of an element, updated on resize (falls back to `fallback` where ResizeObserver is missing). */
export function useWidth<T extends HTMLElement>(fallback = 640): [RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const next = Math.round(entries[0]?.contentRect.width ?? fallback);
      if (next > 0) setWidth(next);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [fallback]);
  return [ref, width];
}

export interface TipState {
  x: number;
  y: number;
  content: ReactNode;
}

/**
 * One tooltip per chart, positioned inside the chart's frame (which is position: relative).
 * `frame` is a callback ref for that element.
 */
export function useTip() {
  const [tip, setTip] = useState<TipState | null>(null);
  const [frameEl, frame] = useState<HTMLDivElement | null>(null);
  const show = useCallback(
    (event: { clientX: number; clientY: number } | DOMRect, content: ReactNode) => {
      if (!frameEl) return;
      const box = frameEl.getBoundingClientRect();
      const point = "clientX" in event ? { x: event.clientX, y: event.clientY } : { x: event.left + event.width / 2, y: event.top };
      const x = Math.min(Math.max(point.x - box.left, 90), Math.max(90, frameEl.clientWidth - 90));
      setTip({ x, y: point.y - box.top, content });
    },
    [frameEl],
  );
  const hide = useCallback(() => setTip(null), []);
  const node = tip ? (
    <div className="ds-tip" role="tooltip" style={{ left: tip.x, top: tip.y }}>
      {tip.content}
    </div>
  ) : null;
  return { frame, show, hide, node };
}

export function TipRow({ color, label, value }: { color?: string; label: string; value: ReactNode }) {
  return (
    <div className="ds-tip-row">
      {color && <span className="ds-tip-key" style={{ background: color }} aria-hidden="true" />}
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}

export function rateLabel(rate: Rate): string {
  if (!rate.n) return "no tests";
  return `${pct(rate.rate)} (${rate.k}/${rate.n})`;
}

export function ciLabel(rate: Rate): string {
  return rate.ci95 ? `95% CI ${pct(rate.ci95[0])}–${pct(rate.ci95[1])}` : "";
}

export function Legend({ items, shape = "rect" }: { items: { label: string; color: string }[]; shape?: "rect" | "line" | "dot" }) {
  return (
    <ul className="ds-legend" aria-label="Legend">
      {items.map((item) => (
        <li key={item.label}>
          <span className={`ds-legend-key ds-legend-${shape}`} style={{ background: item.color }} aria-hidden="true" />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

/** A visually hidden data table that carries every value of a chart (screen readers, no hover needed). */
export function ChartTable({ caption, head, rows }: { caption: string; head: string[]; rows: (string | number)[][] }) {
  return (
    // Wrapped: a table grows to its content and would ignore the 1 px clip itself.
    <div className="ds-sr-only">
    <table>
      <caption>{caption}</caption>
      <thead>
        <tr>
          {head.map((h) => (
            <th key={h} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (j === 0 ? <th key={j} scope="row">{cell}</th> : <td key={j}>{cell}</td>))}
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}
