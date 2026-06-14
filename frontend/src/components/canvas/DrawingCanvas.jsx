/**
 * frontend/src/components/canvas/DrawingCanvas.jsx
 * ==================================================
 * AASB — Main Drawing Canvas
 *
 * Handles two input sources:
 *   1. WebSocket events from the engine (air draw via hand tracking)
 *   2. Mouse/touch events for local drawing (fallback / manual mode)
 *
 * Rendering pipeline:
 *   - All drawing goes through requestAnimationFrame for smooth 60fps
 *   - Stroke points are queued and batch-rendered each frame
 *   - Camera feed is shown as a thumbnail overlay in the bottom-right
 *
 * Canvas architecture:
 *   - Single HTML5 <canvas> element (640×480)
 *   - 2D context with compositing for erase (destination-out)
 *   - Anti-aliased strokes with round line caps
 */

import React, { useRef, useEffect, useCallback } from 'react';
import { useCanvasStore } from '../../store/canvasStore';
import { Download } from 'lucide-react';


// ── Gesture color mapping (matches engine DRAW_COLOR) ────────────────────────
const HAND_COLORS = {
  Left:  '#00ffd2',
  Right: '#33aaff',
};

const GESTURE_LABEL_COLORS = {
  draw:   '#00ffd2',
  erase:  '#ff5533',
  select: '#ffcc00',
  idle:   '#888888',
};


/**
 * DrawingCanvas — Main canvas component with forwardRef.
 *
 * Exposes `getDataURL()` via useImperativeHandle so that parent
 * components (Board → AINotesPanel) can capture the canvas content
 * for AI vision extraction without direct DOM access.
 */
export const DrawingCanvas = React.forwardRef(function DrawingCanvas({ onMessage, sendMessage }, ref) {
  const canvasRef     = useRef(null);
  const prevPointRef  = useRef({ Left: null, Right: null });
  const isDrawingRef  = useRef(false);
  const mousePrevRef  = useRef(null);
  const renderQueueRef = useRef([]);
  const pendingEventsRef = useRef([]);
  const rafRef        = useRef(null);

  const currentTool  = useCanvasStore((s) => s.currentTool);
  const currentColor = useCanvasStore((s) => s.currentColor);
  const brushSize    = useCanvasStore((s) => s.brushSize);
  const gestures     = useCanvasStore((s) => s.gestures);
  const cameraFrame  = useCanvasStore((s) => s.cameraFrame);

  // ── Expose getDataURL to parent via imperative handle ───────────────
  React.useImperativeHandle(ref, () => ({
    getDataURL: () => canvasRef.current?.toDataURL('image/png'),
  }), []);

  // ── Render loop (batches queued draw operations) ─────────────────────
  const renderFrame = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');

    // 1. Process local mouse operations (closure-based)
    const queue = renderQueueRef.current;
    if (queue.length > 0) {
      const ops = queue.splice(0, queue.length);
      for (const op of ops) {
        op(ctx, canvas);
      }
    }

    // 2. Process background WebSocket events (data-based)
    const events = pendingEventsRef.current;
    if (events.length > 0) {
      const batch = events.splice(0, events.length);
      for (const ev of batch) {
        if (ev.type === 'strokes') {
          const { points, hand } = ev;
          const strokeColor = HAND_COLORS[hand] || '#00ffd2';
          
          ctx.beginPath();
          ctx.strokeStyle = strokeColor;
          ctx.lineWidth = 3;
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          
          let prev = prevPointRef.current[hand];
          for (const pt of points) {
            const px = pt.x;
            const py = pt.y;
            if (pt.color) ctx.strokeStyle = pt.color;
            if (pt.size) ctx.lineWidth = pt.size;
            
            if (prev) {
              ctx.moveTo(prev.x, prev.y);
              ctx.lineTo(px, py);
            } else {
              ctx.moveTo(px, py);
              ctx.lineTo(px + 0.5, py + 0.5);
            }
            prev = { x: px, y: py };
          }
          ctx.stroke();
          prevPointRef.current[hand] = prev;
        }
        else if (ev.type === 'stroke') {
          const { x, y, hand } = ev;
          const strokeColor = HAND_COLORS[hand] || '#00ffd2';
          
          ctx.beginPath();
          ctx.strokeStyle = strokeColor;
          ctx.lineWidth = 3;
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          
          const prev = prevPointRef.current[hand];
          if (prev) {
            ctx.moveTo(prev.x, prev.y);
            ctx.lineTo(x, y);
          } else {
            ctx.moveTo(x, y);
            ctx.lineTo(x + 0.5, y + 0.5);
          }
          ctx.stroke();
          prevPointRef.current[hand] = { x, y };
        }
        else if (ev.type === 'end_stroke') {
          prevPointRef.current[ev.hand] = null;
        }
        else if (ev.type === 'erase') {
          const { x, y, radius } = ev;
          const r = radius || 40;
          ctx.save();
          ctx.globalCompositeOperation = 'destination-out';
          ctx.beginPath();
          ctx.arc(x, y, r, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
          prevPointRef.current = { Left: null, Right: null };
        }
        else if (ev.type === 'clear') {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          prevPointRef.current = { Left: null, Right: null };
        }
        else if (ev.type === 'snap_line') {
          const [x1, y1] = ev.p1;
          const [x2, y2] = ev.p2;
          ctx.beginPath();
          ctx.strokeStyle = '#00ffd2';
          ctx.lineWidth = 4;
          ctx.lineCap = 'round';
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
        }
        else if (ev.type === 'shape_corrected') {
          const { shape, bbox } = ev;
          const [x, y, w, h] = bbox;
          ctx.beginPath();
          ctx.strokeStyle = '#00ffd2';
          ctx.lineWidth = 3;
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          if (shape === 'circle') {
            const cx = x + w / 2;
            const cy = y + h / 2;
            const r = (w + h) / 4;
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
          } else if (shape === 'rectangle') {
            ctx.rect(x, y, w, h);
          }
          ctx.stroke();
        }
      }
    }

    rafRef.current = requestAnimationFrame(renderFrame);
  }, []);

  // Start render loop
  useEffect(() => {
    rafRef.current = requestAnimationFrame(renderFrame);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [renderFrame]);

  // ── Register WebSocket message handlers ──────────────────────────────
  useEffect(() => {
    if (!onMessage) return;

    onMessage('stroke', (data) => {
      pendingEventsRef.current.push({ type: 'stroke', ...data });
    });

    onMessage('strokes', (data) => {
      pendingEventsRef.current.push({ type: 'strokes', ...data });
    });

    onMessage('end_stroke', (data) => {
      pendingEventsRef.current.push({ type: 'end_stroke', ...data });
    });

    onMessage('erase', (data) => {
      pendingEventsRef.current.push({ type: 'erase', ...data });
    });

    onMessage('clear', () => {
      pendingEventsRef.current.push({ type: 'clear' });
    });

    onMessage('snap_line', (data) => {
      pendingEventsRef.current.push({ type: 'snap_line', ...data });
    });

    onMessage('shape_corrected', (data) => {
      pendingEventsRef.current.push({ type: 'shape_corrected', ...data });
    });
  }, [onMessage]);

  // ── Mouse drawing (local fallback) ───────────────────────────────────
  const getCanvasPos = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const scaleX = 640 / rect.width;
    const scaleY = 480 / rect.height;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handleMouseDown = (e) => {
    const pos = getCanvasPos(e);
    isDrawingRef.current = true;
    mousePrevRef.current = pos;

    if (currentTool === 'eraser') {
      renderQueueRef.current.push((ctx) => {
        ctx.save();
        ctx.globalCompositeOperation = 'destination-out';
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, 20, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      });
    }
  };

  const handleMouseMove = (e) => {
    if (!isDrawingRef.current) return;
    const pos = getCanvasPos(e);
    const prev = mousePrevRef.current;

    if (currentTool === 'eraser') {
      renderQueueRef.current.push((ctx) => {
        ctx.save();
        ctx.globalCompositeOperation = 'destination-out';
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, 20, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      });
    } else if (currentTool === 'pen' && prev) {
      const color = currentColor;
      const size = brushSize;
      renderQueueRef.current.push((ctx) => {
        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = size;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.moveTo(prev.x, prev.y);
        ctx.lineTo(pos.x, pos.y);
        ctx.stroke();
      });
    }

    mousePrevRef.current = pos;
  };

  const handleMouseUp = () => {
    isDrawingRef.current = false;
    mousePrevRef.current = null;
  };

  // ── Export canvas as PNG ─────────────────────────────────────────────
  const exportPNG = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const link = document.createElement('a');
    link.download = `aasb-canvas-${Date.now()}.png`;
    link.href = canvas.toDataURL('image/png');
    link.click();
  };

  // ── Cursor style ────────────────────────────────────────────────────
  const getCursor = () => {
    if (currentTool === 'eraser') return 'cell';
    return 'crosshair';
  };

  return (
    <div className="canvas-area">
      <div className="canvas-wrapper">
        {/* ── Main Canvas ──────────────────────────────────────────── */}
        <canvas
          ref={canvasRef}
          id="drawing-canvas"
          width={640}
          height={480}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseOut={handleMouseUp}
          style={{ cursor: getCursor() }}
        />

        {/* ── Gesture Indicators ───────────────────────────────────── */}
        {Object.keys(gestures).length > 0 && (
          <div className="gesture-indicator">
            {Object.entries(gestures).map(([hand, gesture]) => (
              <div
                key={hand}
                className="gesture-tag"
                style={{ color: GESTURE_LABEL_COLORS[gesture] || '#888' }}
              >
                <span style={{ fontSize: '10px' }}>
                  {hand === 'Left' ? '🤚' : '✋'}
                </span>
                {hand}: {gesture?.toUpperCase()}
              </div>
            ))}
          </div>
        )}

        {/* ── Canvas Actions ───────────────────────────────────────── */}
        <div className="canvas-actions">
          <button
            className="canvas-action-btn"
            onClick={exportPNG}
            title="Export as PNG"
            id="export-png-btn"
          >
            <Download size={16} />
          </button>
        </div>

        {/* ── Camera Feed Overlay ──────────────────────────────────── */}
        <div className="camera-overlay">
          {cameraFrame ? (
            <img
              src={`data:image/jpeg;base64,${cameraFrame}`}
              alt="Camera feed"
              draggable={false}
            />
          ) : (
            <div className="camera-placeholder">
              <span>📷</span>
              <span>No Camera</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
});
