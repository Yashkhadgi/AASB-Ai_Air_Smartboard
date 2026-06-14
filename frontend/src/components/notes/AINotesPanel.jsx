/**
 * frontend/src/components/notes/AINotesPanel.jsx
 * ================================================
 * AASB — AI Notes Panel (Right Sidebar)
 *
 * Features:
 *   1. Free-text note-taking area with localStorage persistence
 *   2. "Summarize with AI" — sends notes to Claude for summarization
 *   3. "Extract from Canvas" — sends canvas screenshot to Claude Vision
 *   4. "Save Notes" — downloads notes as .txt file
 *
 * AI Integration:
 *   Uses the Anthropic Messages API directly from the browser.
 *   Requires VITE_ANTHROPIC_API_KEY in frontend/.env
 */

import React, { useCallback, useState } from 'react';
import { useCanvasStore } from '../../store/canvasStore';
import { Sparkles, ScanText, Download, X, ChevronRight, Hexagon } from 'lucide-react';


/**
 * Call Claude API via Anthropic Messages endpoint.
 * @param {Array} messages - Messages array for the API
 * @returns {string} The assistant's text response
 */
async function callClaude(messages) {
  const apiKey = import.meta.env.VITE_ANTHROPIC_API_KEY;
  if (!apiKey || apiKey === 'your_anthropic_api_key_here') {
    throw new Error('Set VITE_ANTHROPIC_API_KEY in frontend/.env');
  }

  const response = await fetch('https://api.anthropic.com/v1/messages', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-api-key': apiKey,
      'anthropic-version': '2023-06-01',
      'anthropic-dangerous-direct-browser-access': 'true',
    },
    body: JSON.stringify({
      model: 'claude-haiku-4-5-20251001',
      max_tokens: 1000,
      messages,
    }),
  });

  if (!response.ok) {
    const err = await response.text();
    throw new Error(`Claude API error: ${response.status} — ${err}`);
  }

  const data = await response.json();
  return data.content?.[0]?.text || 'No response from AI.';
}


export function AINotesPanel({ canvasRef }) {
  const notes = useCanvasStore((s) => s.notes);
  const setNotes = useCanvasStore((s) => s.setNotes);
  const aiResponse = useCanvasStore((s) => s.aiResponse);
  const setAiResponse = useCanvasStore((s) => s.setAiResponse);
  const aiLoading = useCanvasStore((s) => s.aiLoading);
  const setAiLoading = useCanvasStore((s) => s.setAiLoading);
  const notesPanelOpen = useCanvasStore((s) => s.notesPanelOpen);
  const toggleNotesPanel = useCanvasStore((s) => s.toggleNotesPanel);

  // ── Mermaid export state ──────────────────────────────────────────────
  const [mermaidResult, setMermaidResult] = useState('');
  const [showMermaidModal, setShowMermaidModal] = useState(false);

  // ── Summarize notes with AI ──────────────────────────────────────────
  const handleSummarize = useCallback(async () => {
    if (!notes.trim()) return;
    setAiLoading(true);
    setAiResponse('');
    try {
      const text = await callClaude([
        {
          role: 'user',
          content: `Please summarize the following notes concisely:\n\n${notes}`,
        },
      ]);
      setAiResponse(text);
    } catch (err) {
      setAiResponse(`Error: ${err.message}`);
    } finally {
      setAiLoading(false);
    }
  }, [notes, setAiLoading, setAiResponse]);

  // ── Extract text/description from canvas ─────────────────────────────
  const handleExtract = useCallback(async () => {
    if (!canvasRef?.current) return;
    setAiLoading(true);
    setAiResponse('');
    try {
      const dataUrl = canvasRef.current.getDataURL();
      // Remove the data:image/png;base64, prefix
      const base64 = dataUrl.split(',')[1];
      const text = await callClaude([
        {
          role: 'user',
          content: [
            {
              type: 'image',
              source: {
                type: 'base64',
                media_type: 'image/png',
                data: base64,
              },
            },
            {
              type: 'text',
              text: 'Please describe what you see in this whiteboard drawing. If there is any text, extract it. If there are shapes or diagrams, describe them.',
            },
          ],
        },
      ]);
      setAiResponse(text);
    } catch (err) {
      setAiResponse(`Error: ${err.message}`);
    } finally {
      setAiLoading(false);
    }
  }, [canvasRef, setAiLoading, setAiResponse]);

  // ── Export canvas to Mermaid.js ───────────────────────────────────────
  const handleMermaidExport = useCallback(async () => {
    const canvasDataURL = canvasRef?.current?.getDataURL();
    if (!canvasDataURL) return;

    const base64 = canvasDataURL.split(',')[1];

    setAiLoading(true);
    try {
      const mermaidCode = await callClaude([
        {
          role: 'user',
          content: [
            {
              type: 'image',
              source: {
                type: 'base64',
                media_type: 'image/png',
                data: base64,
              },
            },
            {
              type: 'text',
              text: 'Analyze this whiteboard drawing. Identify any shapes (rectangles, circles, arrows, lines) and text. Convert the diagram into valid Mermaid.js markdown code. Return ONLY the mermaid code block, nothing else.',
            },
          ],
        },
      ]);
      setMermaidResult(mermaidCode);
      setShowMermaidModal(true);
    } catch (err) {
      console.error('Mermaid export failed:', err);
      setAiResponse(`Error: ${err.message}`);
    } finally {
      setAiLoading(false);
    }
  }, [canvasRef, setAiLoading, setAiResponse]);

  // ── Save notes as .txt ───────────────────────────────────────────────
  const handleSave = useCallback(() => {
    const content = `AASB Notes — ${new Date().toLocaleString()}\n${'═'.repeat(40)}\n\n${notes}\n\n${aiResponse ? `── AI Response ──\n${aiResponse}` : ''}`;
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `aasb-notes-${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }, [notes, aiResponse]);

  // ── Collapsed state ──────────────────────────────────────────────────
  if (!notesPanelOpen) {
    return (
      <button
        className="notes-toggle-btn"
        onClick={toggleNotesPanel}
        title="Open AI Notes"
        id="toggle-notes-panel"
      >
        <ChevronRight size={16} style={{ transform: 'rotate(180deg)' }} />
      </button>
    );
  }

  return (
    <div className="notes-panel" id="ai-notes-panel">
      {/* ── Header ───────────────────────────────────────────────── */}
      <div className="notes-header">
        <div className="notes-title">
          <Sparkles size={14} />
          AI Notes
        </div>
        <button
          className="canvas-action-btn"
          onClick={toggleNotesPanel}
          title="Close panel"
          id="close-notes-btn"
          style={{ width: 28, height: 28 }}
        >
          <X size={14} />
        </button>
      </div>

      {/* ── Text Area ────────────────────────────────────────────── */}
      <textarea
        className="notes-textarea"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="Type your notes here...\n\nUse AI to summarize or extract text from the canvas."
        id="notes-textarea"
      />

      {/* ── AI Response ──────────────────────────────────────────── */}
      {(aiResponse || aiLoading) && (
        <div className="ai-response">
          <div className="ai-response-label">
            {aiLoading ? '⏳ Processing...' : '✨ AI Response'}
          </div>
          {aiLoading ? (
            <div style={{ display: 'flex', justifyContent: 'center', padding: '12px' }}>
              <div className="spinner" />
            </div>
          ) : (
            <div className="ai-response-text">{aiResponse}</div>
          )}
        </div>
      )}

      {/* ── Action Buttons ───────────────────────────────────────── */}
      <div className="notes-actions">
        <button
          className="notes-btn primary"
          onClick={handleSummarize}
          disabled={aiLoading || !notes.trim()}
          id="btn-summarize"
        >
          {aiLoading ? <div className="spinner" /> : <Sparkles size={14} />}
          Summarize with AI
        </button>

        <button
          className="notes-btn primary"
          onClick={handleExtract}
          disabled={aiLoading}
          id="btn-extract"
        >
          {aiLoading ? <div className="spinner" /> : <ScanText size={14} />}
          Extract from Canvas
        </button>

        <button
          className="notes-btn primary"
          onClick={handleMermaidExport}
          disabled={aiLoading}
          id="btn-mermaid-export"
        >
          {aiLoading ? <div className="spinner" /> : <Hexagon size={14} />}
          Export to Mermaid
        </button>

        <button
          className="notes-btn"
          onClick={handleSave}
          id="btn-save-notes"
        >
          <Download size={14} />
          Save Notes
        </button>
      </div>
      {/* ── Mermaid Export Modal ────────────────────────────────── */}
      {showMermaidModal && (
        <div className="mermaid-modal" onClick={() => setShowMermaidModal(false)}>
          <div className="mermaid-modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="mermaid-modal-header">
              <h3><Hexagon size={16} className="mermaid-icon" /> Mermaid.js Export</h3>
              <button
                className="canvas-action-btn"
                onClick={() => setShowMermaidModal(false)}
                title="Close"
                id="close-mermaid-modal"
                style={{ width: 28, height: 28 }}
              >
                <X size={14} />
              </button>
            </div>
            <pre className="mermaid-code"><code>{mermaidResult}</code></pre>
            <div className="mermaid-modal-actions">
              <button
                className="notes-btn primary"
                onClick={() => navigator.clipboard.writeText(mermaidResult)}
                id="btn-copy-mermaid"
              >
                📋 Copy Code
              </button>
              <button
                className="notes-btn primary"
                onClick={() => {
                  const blob = new Blob([mermaidResult], { type: 'text/markdown' });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = 'diagram.md';
                  a.click();
                  URL.revokeObjectURL(url);
                }}
                id="btn-download-mermaid"
              >
                💾 Download .md
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
