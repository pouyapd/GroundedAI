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

const DEFAULT_VIEW = { yaw: -38, pitch: 32, zoom: 1.3 };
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
  const height = 460;
  const w = Math.max(320, width);

  const max = Math.max(1e-9, ...cells.map((c) => (measure === "count" ? c.failures : (c.rate ?? 0))));
  const valueOf = (c: FamilyStageCell) => (measure === "count" ? c.failures : (c.rate ?? 0));
  const nx = EDIT_FAMILIES.length;
  const ny = STAGES.length;

  const project = useMemo(() => {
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
    // Fit the whole scene (floor with its labels, tallest bar) into the frame at this rotation.
    const corners: Vec[] = [];
    for (const x of [-0.9, nx + 0.9]) for (const y of [-0.9, ny + 0.9]) for (const z of [0, HEIGHT]) corners.push([x, y, z]);
    const pts = corners.map(raw);
    const minX = Math.min(...pts.map((p) => p.x));
    const maxX = Math.max(...pts.map((p) => p.x));
    const minY = Math.min(...pts.map((p) => p.y));
    const maxY = Math.max(...pts.map((p) => p.y));
    const padX = Math.min(90, w * 0.08);
    const padY = 22;
    const scale = Math.min((w - 2 * padX) / (maxX - minX), (height - 2 * padY) / (maxY - minY)) * view.zoom;
    const cx = w / 2 - ((minX + maxX) / 2) * scale;
    const cy = height / 2 - ((minY + maxY) / 2) * scale;
    return (p: Vec) => {
      const r = raw(p);
      return { x: cx + r.x * scale, y: cy + r.y * scale, depth: r.depth };
    };
  }, [view, w, nx, ny]);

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
    .map((c) => {
      const i = EDIT_FAMILIES.indexOf(c.family);
      const j = STAGES.indexOf(c.stage);
      const h = c.tests ? Math.max(0.02, (valueOf(c) / max) * HEIGHT) : 0.02;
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

  // Axis labels go on the edges nearest to the viewer.
  const frontY = project([nx / 2, -0.5, 0]).depth < project([nx / 2, ny + 0.5, 0]).depth ? -0.55 : ny + 0.55;
  const sideX = project([-0.5, ny / 2, 0]).depth < project([nx + 0.5, ny / 2, 0]).depth ? -0.55 : nx + 0.55;
  const backX = sideX < 0 ? nx : 0;
  const backY = frontY < 0 ? ny : 0;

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

  const ticks = [0, 0.5, 1];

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
          {/* vertical axis at the back corner */}
          <polyline points={polygon([[backX, backY, 0], [backX, backY, HEIGHT]])} className="ds-axis" fill="none" />
          {ticks.map((t) => {
            const p = project([backX, backY, t * HEIGHT]);
            return (
              <g key={t}>
                <polyline points={polygon([[0, backY, t * HEIGHT], [nx, backY, t * HEIGHT]])} className="ds-grid ds-grid-faint" fill="none" />
                <text x={p.x - 8} y={p.y + 4} className="ds-tick" textAnchor="end">
                  {measure === "count" ? Math.round(t * max) : pct(t * max)}
                </text>
              </g>
            );
          })}
          {(() => {
            const p = project([backX, backY, HEIGHT * 1.12]);
            return (
              <text x={p.x} y={p.y} className="ds-axis-title" textAnchor="middle">
                {measure === "count" ? "Failures" : "Failure rate"}
              </text>
            );
          })()}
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
          {/* family labels on the near edge */}
          {EDIT_FAMILIES.map((family, i) => {
            const p = project([i + 0.5, frontY, 0]);
            return (
              <text key={family} x={p.x} y={p.y + 14} className="ds-tick ds-tick-strong" textAnchor="middle">
                {familyName(family)}
              </text>
            );
          })}
          {STAGES.map((stage, j) => {
            const p = project([sideX, j + 0.5, 0]);
            return (
              <text key={stage} x={p.x} y={p.y + 4} className="ds-tick ds-tick-strong" textAnchor={sideX < 0 ? "end" : "start"}>
                {STAGE_NAME[stage]}
              </text>
            );
          })}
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
