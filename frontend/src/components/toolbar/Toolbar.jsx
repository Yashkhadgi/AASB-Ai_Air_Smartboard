/**
 * frontend/src/components/toolbar/Toolbar.jsx
 * ==============================================
 * AASB — Left Sidebar Toolbar
 *
 * Contains:
 *   1. Drawing tools (pen, rectangle, circle, line, eraser)
 *   2. Clear all button
 *   3. Color palette (7 colors)
 *   4. Brush size selector (S/M/L)
 *   5. Feature toggles (Air Draw, Snap, Shape)
 */

import React from 'react';
import {
  useCanvasStore,
  COLORS,
  BRUSH_SIZES,
  TOOLS,
} from '../../store/canvasStore';
import {
  Pen, Square, Circle, Minus,
  Eraser, Trash2, Hand, Ruler, Shapes,
} from 'lucide-react';

// Map tool IDs to lucide icons
const TOOL_ICONS = {
  pen:       Pen,
  rectangle: Square,
  circle:    Circle,
  line:      Minus,
  eraser:    Eraser,
};

export function Toolbar({ onClear, onToggleAirDraw }) {
  const currentTool    = useCanvasStore((s) => s.currentTool);
  const currentColor   = useCanvasStore((s) => s.currentColor);
  const brushSize      = useCanvasStore((s) => s.brushSize);
  const airDrawEnabled = useCanvasStore((s) => s.airDrawEnabled);
  const snapEnabled    = useCanvasStore((s) => s.snapEnabled);
  const shapeEnabled   = useCanvasStore((s) => s.shapeEnabled);

  const setTool      = useCanvasStore((s) => s.setTool);
  const setColor     = useCanvasStore((s) => s.setColor);
  const setBrushSize = useCanvasStore((s) => s.setBrushSize);
  const setSnap      = useCanvasStore((s) => s.setSnap);
  const setShape     = useCanvasStore((s) => s.setShape);

  return (
    <div className="toolbar" id="toolbar">
      {/* ── Tools ───────────────────────────────────────────────────── */}
      <div className="toolbar-section">
        <span className="toolbar-label">Tools</span>
        {TOOLS.map((tool) => {
          const Icon = TOOL_ICONS[tool.id];
          return (
            <button
              key={tool.id}
              className={`tool-btn ${currentTool === tool.id ? 'active' : ''}`}
              onClick={() => setTool(tool.id)}
              title={tool.label}
              id={`tool-${tool.id}`}
            >
              {Icon ? <Icon size={20} /> : tool.icon}
            </button>
          );
        })}

        {/* Clear All */}
        <button
          className="tool-btn danger"
          onClick={onClear}
          title="Clear All"
          id="tool-clear"
        >
          <Trash2 size={20} />
        </button>
      </div>

      <div className="toolbar-divider" />

      {/* ── Colors ──────────────────────────────────────────────────── */}
      <div className="toolbar-section">
        <span className="toolbar-label">Color</span>
        <div className="color-grid">
          {COLORS.map((c) => (
            <button
              key={c.name}
              className={`color-swatch ${currentColor === c.hex ? 'active' : ''}`}
              style={{ background: c.hex }}
              onClick={() => {
                setColor(c.hex);
                if (currentTool === 'eraser') setTool('pen');
              }}
              title={c.name}
              id={`color-${c.name}`}
            />
          ))}
        </div>
      </div>

      <div className="toolbar-divider" />

      {/* ── Brush Size ──────────────────────────────────────────────── */}
      <div className="toolbar-section">
        <span className="toolbar-label">Size</span>
        <div className="brush-sizes">
          {BRUSH_SIZES.map((b) => (
            <button
              key={b.label}
              className={`brush-size-btn ${brushSize === b.size ? 'active' : ''}`}
              onClick={() => setBrushSize(b.size)}
              title={`${b.label} (${b.size}px)`}
              id={`brush-${b.label}`}
            >
              <div
                className="brush-dot"
                style={{ width: b.size + 4, height: b.size + 4 }}
              />
            </button>
          ))}
        </div>
      </div>

      <div className="toolbar-divider" />

      {/* ── Toggles ─────────────────────────────────────────────────── */}
      <div className="toolbar-section">
        <span className="toolbar-label">Mode</span>

        {/* Air Draw */}
        <button
          className={`toggle-btn ${airDrawEnabled ? 'on' : 'off'}`}
          onClick={onToggleAirDraw}
          title="Air Draw (hand tracking)"
          id="toggle-airdraw"
        >
          🖐️
        </button>

        {/* Snap */}
        <button
          className={`toggle-btn ${snapEnabled ? 'on' : 'off'}`}
          onClick={() => setSnap(!snapEnabled)}
          title="Snap to angles"
          id="toggle-snap"
        >
          📐
        </button>

        {/* Shape Auto-correct */}
        <button
          className={`toggle-btn ${shapeEnabled ? 'on' : 'off'}`}
          onClick={() => setShape(!shapeEnabled)}
          title="Shape auto-correct"
          id="toggle-shape"
        >
          🔷
        </button>
      </div>
    </div>
  );
}
