/**
 * frontend/src/pages/Board.jsx
 * =============================
 * AASB — Main Board Page
 *
 * Assembles the full smartboard UI:
 *   Header (logo + status indicators)
 *   Board layout (Toolbar | Drawing Canvas | AI Notes Panel)
 *
 * Responsibilities:
 *   - WebSocket connection management via useWebSocket hook
 *   - Engine start/stop via REST API calls
 *   - Routing events between components
 */

import React, { useRef, useCallback } from 'react';
import { DrawingCanvas } from '../components/canvas/DrawingCanvas';
import { Toolbar } from '../components/toolbar/Toolbar';
import { AINotesPanel } from '../components/notes/AINotesPanel';
import { useWebSocket } from '../hooks/useWebSocket';
import { useCanvasStore } from '../store/canvasStore';

export const Board = () => {
  const canvasRef = useRef(null);
  const { status, sendMessage, onMessage } = useWebSocket();

  const isConnected   = useCanvasStore((s) => s.isConnected);
  const engineRunning = useCanvasStore((s) => s.engineRunning);
  const airDrawEnabled = useCanvasStore((s) => s.airDrawEnabled);
  const setAirDraw    = useCanvasStore((s) => s.setAirDraw);
  const notesPanelOpen = useCanvasStore((s) => s.notesPanelOpen);

  // ── Clear canvas ────────────────────────────────────────────────────
  const handleClear = useCallback(() => {
    sendMessage({ type: 'clear' });
    // Also trigger local clear via the onMessage handler
    // The WebSocket will broadcast it back to us
  }, [sendMessage]);

  // ── Toggle Air Draw (start/stop engine) ─────────────────────────────
  const handleToggleAirDraw = useCallback(async () => {
    const newState = !airDrawEnabled;
    setAirDraw(newState);
    try {
      const endpoint = newState ? '/api/engine/start' : '/api/engine/stop';
      await fetch(endpoint, { method: 'POST' });
    } catch (err) {
      console.error('[Board] Engine toggle failed:', err);
      setAirDraw(!newState); // revert on failure
    }
  }, [airDrawEnabled, setAirDraw]);

  // ── Status label ────────────────────────────────────────────────────
  const statusLabel =
    status === 'connected'   ? 'Connected' :
    status === 'connecting'  ? 'Connecting...' :
                               'Disconnected';
  const statusClass =
    status === 'connected'   ? 'connected' :
    status === 'connecting'  ? 'connecting' :
                               'disconnected';

  return (
    <div className="app-layout" id="aasb-board">
      {/* ══════════════════════════════════════════════════════════════ */}
      {/* ── Header ─────────────────────────────────────────────────── */}
      {/* ══════════════════════════════════════════════════════════════ */}
      <header className="header" id="header">
        <div className="header-left">
          <div className="header-logo">
            <div className="header-logo-icon">A</div>
            <div>
              <div className="header-title">AASB</div>
              <div className="header-subtitle">AI Air Smartboard</div>
            </div>
          </div>
        </div>

        <div className="header-right">
          {/* Engine status badge */}
          <div className={`engine-badge ${engineRunning ? 'running' : 'stopped'}`} id="engine-status">
            <span>{engineRunning ? '⚡' : '⏸️'}</span>
            Engine: {engineRunning ? 'Running' : 'Stopped'}
          </div>

          {/* WebSocket connection status */}
          <div className="header-status" id="ws-status">
            <div className={`status-dot ${statusClass}`} />
            {statusLabel}
          </div>
        </div>
      </header>

      {/* ══════════════════════════════════════════════════════════════ */}
      {/* ── Board Layout ───────────────────────────────────────────── */}
      {/* ══════════════════════════════════════════════════════════════ */}
      <div className="board-layout">
        {/* Toolbar (left sidebar) */}
        <Toolbar
          onClear={handleClear}
          onToggleAirDraw={handleToggleAirDraw}
        />

        {/* Main Canvas (center) */}
        <DrawingCanvas
          ref={canvasRef}
          onMessage={onMessage}
          sendMessage={sendMessage}
        />

        {/* AI Notes Panel (right sidebar) */}
        <AINotesPanel canvasRef={canvasRef} />
      </div>
    </div>
  );
};
