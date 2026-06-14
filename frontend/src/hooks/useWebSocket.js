/**
 * frontend/src/hooks/useWebSocket.js
 * ====================================
 * AASB — WebSocket Hook with Auto-Reconnect
 *
 * Connects to the backend at /ws/browser and handles all incoming
 * message types from the engine pipeline:
 *
 *   stroke        → draw point on canvas
 *   erase         → erase circle on canvas
 *   clear         → clear entire canvas
 *   end_stroke    → end current stroke (reset prev point)
 *   gesture       → update gesture HUD
 *   camera_frame  → update camera feed thumbnail
 *   engine_status → engine started/stopped
 *   snap_line     → snapped line endpoints
 *   shape_corrected → shape auto-correction result
 *
 * Messages are dispatched to per-type callback refs so the canvas
 * component can handle them without re-renders.
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import { useCanvasStore } from '../store/canvasStore';


/**
 * Build the WebSocket URL based on the current page location.
 * In dev (Vite proxy), this goes through localhost:5173/ws/browser → proxy → :8000
 * In production, it hits the same origin.
 */
function getWsUrl() {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${proto}://${window.location.host}/ws/browser`;
}


export function useWebSocket() {
  const [status, setStatus] = useState('disconnected'); // 'connected' | 'disconnected' | 'connecting'
  const wsRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const handlersRef = useRef({});

  const {
    setConnected,
    setEngineRunning,
    setGesture,
    setCameraFrame,
  } = useCanvasStore();

  // ── Register per-type handlers (called by canvas component) ──────────
  const onMessage = useCallback((type, handler) => {
    handlersRef.current[type] = handler;
  }, []);

  // ── Send a message to the backend ────────────────────────────────────
  const sendMessage = useCallback((msg) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(msg));
    }
  }, []);

  // ── Connection lifecycle ─────────────────────────────────────────────
  useEffect(() => {
    let mounted = true;
    let retryDelay = 1000; // start at 1s, max 8s

    function connect() {
      if (!mounted) return;

      const url = getWsUrl();
      setStatus('connecting');

      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!mounted) return;
        setStatus('connected');
        setConnected(true);
        retryDelay = 1000; // reset backoff
        console.log('[WS] Connected to backend');
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          const { type } = data;

          const processMessage = () => {
            // Dispatch to store for global state
            if (type === 'engine_status') {
              setEngineRunning(data.running);
            } else if (type === 'gesture') {
              setGesture(data.hand, data.gesture);
            } else if (type === 'camera_frame') {
              setCameraFrame(data.data, data.fps);
            }

            // Dispatch to per-type handlers (for canvas rendering)
            const handler = handlersRef.current[type];
            if (handler) {
              handler(data);
            }
          };

          if (type === 'camera_frame') {
            if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
              window.requestIdleCallback(() => processMessage(), { timeout: 100 });
            } else {
              setTimeout(processMessage, 0);
            }
          } else {
            processMessage();
          }
        } catch (e) {
          console.error('[WS] Failed to parse message:', e);
        }
      };

      ws.onclose = () => {
        if (!mounted) return;
        setStatus('disconnected');
        setConnected(false);
        console.log(`[WS] Disconnected. Retrying in ${retryDelay / 1000}s...`);

        // Exponential backoff reconnect (1s → 2s → 4s → 8s max)
        reconnectTimerRef.current = setTimeout(() => {
          retryDelay = Math.min(retryDelay * 2, 8000);
          connect();
        }, retryDelay);
      };

      ws.onerror = (err) => {
        console.error('[WS] Error:', err);
        ws.close();
      };
    }

    connect();

    return () => {
      mounted = false;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return { status, sendMessage, onMessage };
}
