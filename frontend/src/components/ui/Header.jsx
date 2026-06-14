/**
 * frontend/src/components/ui/Header.jsx
 * =======================================
 * AASB — Top Header Bar
 *
 * Displays:
 *   - Logo and title
 *   - WebSocket connection status (🟢/🔴/🟡)
 *   - Engine running badge
 *   - Notes panel toggle
 */

import React from 'react';
import { useCanvasStore } from '../../store/canvasStore';

const STATUS_MAP = {
  connected:    { label: 'Connected',    className: 'connected'    },
  disconnected: { label: 'Disconnected', className: 'disconnected' },
  connecting:   { label: 'Connecting…',  className: 'connecting'   },
};

export function Header({ wsStatus }) {
  const engineRunning  = useCanvasStore((s) => s.engineRunning);
  const notesPanelOpen = useCanvasStore((s) => s.notesPanelOpen);
  const toggleNotes    = useCanvasStore((s) => s.toggleNotesPanel);

  const statusInfo = STATUS_MAP[wsStatus] || STATUS_MAP.disconnected;

  return (
    <header className="header" id="aasb-header">
      {/* ── Left: Logo ──────────────────────────────────────────────── */}
      <div className="header-left">
        <div className="header-logo">
          <div className="header-logo-icon">A</div>
          <div>
            <div className="header-title">AASB</div>
            <div className="header-subtitle">AI Air Smartboard</div>
          </div>
        </div>
      </div>

      {/* ── Right: Status & Controls ────────────────────────────────── */}
      <div className="header-right">
        {/* Engine badge */}
        <div className={`engine-badge ${engineRunning ? 'running' : 'stopped'}`}>
          <span style={{ fontSize: '10px' }}>{engineRunning ? '⚡' : '⏸'}</span>
          Engine: {engineRunning ? 'Running' : 'Stopped'}
        </div>

        {/* WebSocket status */}
        <div className="header-status" id="ws-status">
          <div className={`status-dot ${statusInfo.className}`} />
          {statusInfo.label}
        </div>

        {/* Notes toggle */}
        <button
          className="tool-btn"
          onClick={toggleNotes}
          title={notesPanelOpen ? 'Hide Notes' : 'Show Notes'}
          id="toggle-notes-btn"
          style={{ width: 36, height: 36 }}
        >
          {notesPanelOpen ? '📝' : '📋'}
        </button>
      </div>
    </header>
  );
}
