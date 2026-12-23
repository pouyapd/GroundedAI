/**
 * The failure landscape: X = edit family, Y = pipeline stage, Z = failures (count or rate).
 * Plain SVG with an orthographic projection: no 3D library, a few hundred elements at most.
 */
import { Minus, Plus, RotateCcw, RotateCw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { pct } from "../format";
import { FAMILY_HINT, STAGE_NAME, familyName, stageColor } from "../labels";
import { EDIT_FAMILIES, type FamilyStageCell } from "../metrics";
import { STAGES, type Stage } from "../types";
import { IconButton } from "../ui/ui";
import { useTip, useWidth } from "./common";

interface Props {
  cells: FamilyStageCell[];
  measure: "count" | "rate";
  onOpen?: (family: string, stage: Stage) => void;
  caption: string;
}

const DEFAULT_VIEW = { yaw: -38, pitch: 32, zoom: 1 };
const HEIGHT = 3.2; // world units of the tallest bar
const SIZE = 0.62; // bar footprint

type Vec = [number, number, number];

export default function Landscape3D({ cells, measure, onOpen, caption }: Props) {
  const [wrap, width] = useWidth<HTMLDivElement>(720);
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  const [view, setView] = useState(DEFAULT_VIEW);
  const [hovered, setHovered] = useState<string | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const dragged = useRef(false); // the click that ends a drag is not a bar click
  const w = Math.max(280, width);
  const height = Math.round(Math.min(460, Math.max(220, w * 0.55)));

  const max = Math.max(1e-9, ...cells.map((c) => (measure === "count" ? c.failures : (c.rate ?? 0))));
  const nx = EDIT_FAMILIES.length;
  const ny = STAGES.length;

  // Bar heights in world units; empty cells keep a thin floor tile.
  const heights = useMemo(() => {
    const value = (c: FamilyStageCell) => (measure === "count" ? c.failures : (c.rate ?? 0));
    const top = Math.max(1e-9, ...cells.map(value));
    return cells.map((c) => (c.tests ? Math.max(0.02, (value(c) / top) * HEIGHT) : 0.02));
  }, [cells, measure]);

  const layout = useMemo(() => {
    const yaw = (view.yaw * Math.PI) / 180;
    const pitch = (view.pitch * Math.PI) / 180;
    const raw = (p: Vec) => {
      const x = p[0] - nx / 2;
      const y = p[1] - ny / 2;
      const z = p[2];
      const xr = x * Math.cos(yaw) - y * Math.sin(yaw);
      const yr = x * Math.sin(yaw) + y * Math.cos(yaw);
      const up = z * Math.cos(pitch) + yr * Math.sin(pitch);
      const depth = yr * Math.cos(pitch) - z * Math.sin(pitch);
      return { x: xr, y: -up, depth };
    };
    const depthOf = (p: Vec) => raw(p).depth;

    // Labels go on the edges nearest to the viewer; the floor's back corner carries the grid walls.
    const frontY = depthOf([nx / 2, -0.5, 0]) < depthOf([nx / 2, ny + 0.5, 0]) ? -0.55 : ny + 0.55;
    const sideX = depthOf([-0.5, ny / 2, 0]) < depthOf([nx + 0.5, ny / 2, 0]) ? -0.55 : nx + 0.55;
    const backX = sideX < 0 ? nx : 0;
    const backY = frontY < 0 ? ny : 0;

    // The height axis stands on the floor corner furthest left on screen (on a tie, the farther one):
    // no bar can stand to the left of it, so its tick labels never sit among the bars.
    const floor: Vec[] = [
      [0, 0, 0],
      [nx, 0, 0],
      [nx, ny, 0],
      [0, ny, 0],
    ];
    const axis = floor.reduce((best, corner) => {
      const a = raw(corner);
      const b = raw(best);
      return a.x < b.x - 1e-6 || (Math.abs(a.x - b.x) <= 1e-6 && a.depth > b.depth) ? corner : best;
    });

    // Everything that is drawn: geometry points and text boxes (pixel offsets around an anchor).
    const CHAR = 6.4; // average glyph width of the 11px labels
    // The floor, the axis and the tops of the two grid walls at the back.
    const points: Vec[] = [
      ...floor,
      [axis[0], axis[1], HEIGHT],
      [0, backY, HEIGHT],
      [nx, backY, HEIGHT],
      [backX, 0, HEIGHT],
      [backX, ny, HEIGHT],
    ];
    cells.forEach((c, k) => {
      const i = EDIT_FAMILIES.indexOf(c.family);
      const j = STAGES.indexOf(c.stage);
      const h = heights[k] ?? 0;
      for (const [x, y] of [
        [i, j],
        [i + 1, j],
        [i, j + 1],
        [i + 1, j + 1],
      ] as const)
        points.push([x, y, h]);
    });
    type Box = { at: Vec; left: number; right: number; top: number; bottom: number };
    const boxes: Box[] = [];
    EDIT_FAMILIES.forEach((family, i) => {
      const half = (familyName(family).length * CHAR) / 2;
      boxes.push({ at: [i + 0.5, frontY, 0], left: -half, right: half, top: 4, bottom: 18 });
    });
    STAGES.forEach((stage, j) => {
      const width = STAGE_NAME[stage].length * CHAR;
      boxes.push({ at: [sideX, j + 0.5, 0], left: sideX < 0 ? -width : 0, right: sideX < 0 ? 0 : width, top: -6, bottom: 8 });
    });
    for (const t of [0, 0.5, 1]) boxes.push({ at: [axis[0], axis[1], t * HEIGHT], left: -44, right: 0, top: -6, bottom: 8 });
    boxes.push({ at: [axis[0], axis[1], HEIGHT], left: -40, right: 40, top: -26, bottom: 0 });

    // Fit: scale and centre so the union of all of it fills the frame; a few rounds settle it.
    const rawPoints = points.map(raw);
    const rawBoxes = boxes.map((b) => ({ ...b, r: raw(b.at) }));
    const margin = 8;
    const bounds = (scale: number) => {
      let x0 = Infinity;
      let x1 = -Infinity;
      let y0 = Infinity;
      let y1 = -Infinity;
      for (const r of rawPoints) {
        x0 = Math.min(x0, r.x * scale);
        x1 = Math.max(x1, r.x * scale);
        y0 = Math.min(y0, r.y * scale);
        y1 = Math.max(y1, r.y * scale);
      }
      for (const b of rawBoxes) {
        x0 = Math.min(x0, b.r.x * scale + b.left);
        x1 = Math.max(x1, b.r.x * scale + b.right);
        y0 = Math.min(y0, b.r.y * scale + b.top);
        y1 = Math.max(y1, b.r.y * scale + b.bottom);
      }
      return { x0, x1, y0, y1 };
    };
    const span = (values: number[]) => Math.max(...values) - Math.min(...values);
    const spanX = span(rawPoints.map((r) => r.x));
    const spanY = span(rawPoints.map((r) => r.y));
    // Text beyond the geometry takes fixed pixels; the geometry gets the rest. A few rounds settle it.
    let scale = 1;
    for (let round = 0; round < 8; round += 1) {
      const b = bounds(scale);
      const extraX = b.x1 - b.x0 - spanX * scale;
      const extraY = b.y1 - b.y0 - spanY * scale;
      const next = Math.max(4, Math.min((w - 2 * margin - extraX) / spanX, (height - 2 * margin - extraY) / spanY));
      if (Math.abs(next - scale) < 0.01) break;
      scale = next;
    }
    const fitted = bounds(scale);
    const cx = w / 2 - (fitted.x0 + fitted.x1) / 2;
    const cy = height / 2 - (fitted.y0 + fitted.y1) / 2;
    // Zoom around the centre of the frame.
    const zoom = view.zoom;
    const project = (p: Vec) => {
      const r = raw(p);
      return { x: w / 2 + (cx - w / 2 + r.x * scale) * zoom, y: height / 2 + (cy - height / 2 + r.y * scale) * zoom, depth: r.depth };
    };
    return { project, frontY, sideX, backX, backY, axis };
  }, [view, w, height, nx, ny, heights, cells]);
  const { project, frontY, sideX, backX, backY, axis } = layout;

  // Which sides of a box face the camera (rotated normal points towards the viewer).
  const yawRad = (view.yaw * Math.PI) / 180;
  const faces: { key: string; normal: [number, number] }[] = [
    { key: "front", normal: [0, -1] },
    { key: "back", normal: [0, 1] },
    { key: "left", normal: [-1, 0] },
    { key: "right", normal: [1, 0] },
  ];
  const visibleSides = faces.filter(({ normal: [nxx, nyy] }) => nxx * Math.sin(yawRad) + nyy * Math.cos(yawRad) < -1e-6);

  const bars = cells
    .map((c, k) => {
      const i = EDIT_FAMILIES.indexOf(c.family);
      const j = STAGES.indexOf(c.stage);
      const h = heights[k] ?? 0.02;
      const x0 = i + (1 - SIZE) / 2;
      const y0 = j + (1 - SIZE) / 2;
      const x1 = x0 + SIZE;
      const y1 = y0 + SIZE;
      const centre = project([i + 0.5, j + 0.5, 0]);
      return { c, i, j, h, x0, y0, x1, y1, depth: centre.depth };
    })
    .sort((a, b) => b.depth - a.depth);

  const polygon = (points: Vec[]) =>
    points
      .map(project)
      .map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`)
      .join(" ");

  useEffect(() => {
    const element = svg.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      setView((v) => ({ ...v, zoom: Math.min(2.2, Math.max(0.6, v.zoom * (event.deltaY < 0 ? 1.08 : 0.92))) }));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, []);

  function rotate(dYaw: number, dPitch = 0) {
    setView((v) => ({ ...v, yaw: v.yaw + dYaw, pitch: Math.min(80, Math.max(8, v.pitch + dPitch)) }));
  }

  function content(c: FamilyStageCell) {
    return (
      <>
        <div className="ds-tip-title">
          {familyName(c.family)} · {STAGE_NAME[c.stage]}
        </div>
        <div className="ds-tip-row">
          <strong>{c.failures}</strong>
          <span>
            of {c.tests} tests fail first here ({pct(c.rate)})
          </span>
        </div>
        <div className="ds-tip-note">{FAMILY_HINT[c.family]}</div>
        {c.failures > 0 && onOpen && <div className="ds-tip-note">Click to inspect these failures</div>}
      </>
    );
  }

  // Tick positions as fractions of the tallest bar. Counts get whole, distinct values (with one failure: 0 and 1).
  const ticks =
    measure === "count"
      ? [...new Set([0, Math.round(max / 2), Math.round(max)])].filter((v) => v <= max).map((v) => v / max)
      : [0, 0.5, 1];
  const CHAR_PX = 6.4;
  type Placed = { left: number; right: number; top: number; bottom: number };
  const placed: Placed[] = [];
  const axisLabels: { key: string; text: string; x: number; y: number; anchor: "middle" | "start" | "end" }[] = [];
  const place = (key: string, text: string, x: number, y: number, anchor: "middle" | "start" | "end") => {
    const width = text.length * CHAR_PX;
    const left = anchor === "middle" ? x - width / 2 : anchor === "end" ? x - width : x;
    const box = { left: left - 3, right: left + width + 3, top: y - 10, bottom: y + 3 };
    if (placed.some((b) => b.left < box.right && box.left < b.right && b.top < box.bottom && box.top < b.bottom)) return;
    placed.push(box);
    axisLabels.push({ key, text, x, y, anchor });
  };
  EDIT_FAMILIES.forEach((family, i) => {
    const p = project([i + 0.5, frontY, 0]);
    place(family, familyName(family), p.x, p.y + 14, "middle");
  });
  STAGES.forEach((stage, j) => {
    const p = project([sideX, j + 0.5, 0]);
    place(stage, STAGE_NAME[stage], p.x, p.y + 4, sideX < 0 ? "end" : "start");
  });

  return (
    <div className="ds-chart-frame ds-landscape" ref={tipFrame}>
      <div className="ds-landscape-tools">
        <IconButton icon={RotateCcw} label="Rotate left" onClick={() => rotate(-15)} />
        <IconButton icon={RotateCw} label="Rotate right" onClick={() => rotate(15)} />
        <IconButton icon={Plus} label="Zoom in" onClick={() => setView((v) => ({ ...v, zoom: Math.min(2.2, v.zoom * 1.15) }))} />
        <IconButton icon={Minus} label="Zoom out" onClick={() => setView((v) => ({ ...v, zoom: Math.max(0.6, v.zoom / 1.15) }))} />
        <button type="button" className="ds-btn ds-btn-ghost ds-btn-sm" onClick={() => setView(DEFAULT_VIEW)}>
          Reset view
        </button>
      </div>
      <div ref={wrap}>
        <svg
          ref={svg}
          width={w}
          height={height}
          className="ds-svg ds-landscape-svg"
          role="img"
          tabIndex={0}
          aria-label={`${caption}. Drag or use the arrow keys to rotate, plus and minus to zoom.`}
          onPointerDown={(event) => {
            drag.current = { x: event.clientX, y: event.clientY, moved: false };
          }}
          onPointerMove={(event) => {
            const d = drag.current;
            if (!d) return;
            const dx = event.clientX - d.x;
            const dy = event.clientY - d.y;
            // Capture only once it is a drag, so a plain click still reaches the bar under it.
            if (!d.moved && Math.abs(dx) + Math.abs(dy) < 4) return;
            if (!d.moved) event.currentTarget.setPointerCapture?.(event.pointerId);
            drag.current = { x: event.clientX, y: event.clientY, moved: true };
            rotate(dx * 0.45, dy * 0.3);
          }}
          onPointerUp={() => {
            dragged.current = drag.current?.moved ?? false;
            drag.current = null;
          }}
          onPointerCancel={() => (drag.current = null)}
          onKeyDown={(event) => {
            const actions: Record<string, () => void> = {
              ArrowLeft: () => rotate(-8),
              ArrowRight: () => rotate(8),
              ArrowUp: () => rotate(0, 5),
              ArrowDown: () => rotate(0, -5),
              "+": () => setView((v) => ({ ...v, zoom: Math.min(2.2, v.zoom * 1.1) })),
              "=": () => setView((v) => ({ ...v, zoom: Math.min(2.2, v.zoom * 1.1) })),
              "-": () => setView((v) => ({ ...v, zoom: Math.max(0.6, v.zoom / 1.1) })),
              "0": () => setView(DEFAULT_VIEW),
            };
            const action = actions[event.key];
            if (action) {
              event.preventDefault();
              action();
            }
          }}
        >
          {/* floor */}
          {Array.from({ length: nx + 1 }, (_, i) => (
            <polyline key={`gx${i}`} points={polygon([[i, 0, 0], [i, ny, 0]])} className="ds-grid" fill="none" />
          ))}
          {Array.from({ length: ny + 1 }, (_, j) => (
            <polyline key={`gy${j}`} points={polygon([[0, j, 0], [nx, j, 0]])} className="ds-grid" fill="none" />
          ))}
          {/* grid walls at the back, and the height axis on the leftmost floor corner */}
          {ticks.map((t) => (
            <g key={t}>
              <polyline points={polygon([[0, backY, t * HEIGHT], [nx, backY, t * HEIGHT]])} className="ds-grid ds-grid-faint" fill="none" />
              <polyline points={polygon([[backX, 0, t * HEIGHT], [backX, ny, t * HEIGHT]])} className="ds-grid ds-grid-faint" fill="none" />
            </g>
          ))}
          <polyline points={polygon([[axis[0], axis[1], 0], [axis[0], axis[1], HEIGHT]])} className="ds-axis" fill="none" />
          {/* bars, far to near */}
          {bars.map(({ c, h, x0, y0, x1, y1 }) => {
            const id = `${c.family}|${c.stage}`;
            const empty = !c.tests || c.failures === 0;
            const color = stageColor(c.stage);
            const sides: Record<string, Vec[]> = {
              front: [[x0, y0, 0], [x1, y0, 0], [x1, y0, h], [x0, y0, h]],
              back: [[x0, y1, 0], [x1, y1, 0], [x1, y1, h], [x0, y1, h]],
              left: [[x0, y0, 0], [x0, y1, 0], [x0, y1, h], [x0, y0, h]],
              right: [[x1, y0, 0], [x1, y1, 0], [x1, y1, h], [x1, y0, h]],
            };
            const top: Vec[] = [[x0, y0, h], [x1, y0, h], [x1, y1, h], [x0, y1, h]];
            const handlers = {
              onMouseMove: (event: React.MouseEvent) => {
                setHovered(id);
                showTip(event, content(c));
              },
              onMouseLeave: () => {
                setHovered(null);
                hideTip();
              },
              onClick: () => {
                if (dragged.current) return;
                if (c.failures > 0) onOpen?.(c.family, c.stage);
              },
            };
            return (
              <g
                key={id}
                className={`ds-bar3d${empty ? " ds-bar3d-empty" : ""}${hovered === id ? " ds-bar3d-hover" : ""}`}
                style={{ cursor: c.failures > 0 && onOpen ? "pointer" : "default" }}
                {...handlers}
              >
                {!empty &&
                  visibleSides.map(({ key }, k) => (
                    <polygon
                      key={key}
                      points={polygon(sides[key]!)}
                      fill={`color-mix(in srgb, ${color} ${k === 0 ? 70 : 52}%, #000)`}
                    />
                  ))}
                <polygon points={polygon(top)} fill={empty ? "var(--surface-3)" : color} />
              </g>
            );
          })}
          {/* tick labels last, so no bar is drawn over them */}
          {ticks.map((t) => {
            const p = project([axis[0], axis[1], t * HEIGHT]);
            return (
              <g key={t}>
                <polyline points={`${(p.x - 5).toFixed(1)},${p.y.toFixed(1)} ${p.x.toFixed(1)},${p.y.toFixed(1)}`} className="ds-axis" fill="none" />
                <text x={p.x - 8} y={p.y + 4} className="ds-tick ds-tick-halo" textAnchor="end">
                  {measure === "count" ? String(Math.round(t * max)) : pct(t * max)}
                </text>
              </g>
            );
          })}
          {(() => {
            const p = project([axis[0], axis[1], HEIGHT]);
            return (
              <text x={p.x} y={p.y - 12} className="ds-axis-title ds-tick-halo" textAnchor="middle">
                {measure === "count" ? "Failures" : "Failure rate"}
              </text>
            );
          })()}
          {/* axis labels; one that would collide with a label already placed is left out (names stay in the tooltip and table) */}
          {axisLabels.map((label) => (
            <text key={label.key} x={label.x} y={label.y} className="ds-tick ds-tick-strong ds-tick-halo" textAnchor={label.anchor}>
              {label.text}
            </text>
          ))}
        </svg>
      </div>
      <p className="ds-chart-note">
        Drag to rotate, scroll or use the buttons to zoom; with the chart focused, use the arrow keys and + / −. Bar colour is the
        stage, bar height the {measure === "count" ? "number of failures" : "failure rate"} that start there.
      </p>
      {tipNode}
    </div>
  );
}
