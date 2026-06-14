/**
 * frontend/src/store/canvasStore.js
 * ==================================
 * AASB — Global State Store (Zustand)
 *
 * Single source of truth for all UI state:
 *   - Drawing tools and settings
 *   - Engine / connection status
 *   - Feature toggles (snap, shape, air draw)
 *   - AI notes content
 *   - Gesture states per hand
 */

import { create } from 'zustand';

// ── Color palette ────────────────────────────────────────────────────────────
export const COLORS = [
  { name: 'white',  hex: '#ffffff' },
  { name: 'red',    hex: '#ff3366' },
  { name: 'blue',   hex: '#33ccff' },
  { name: 'green',  hex: '#00ff66' },
  { name: 'yellow', hex: '#ffcc00' },
  { name: 'orange', hex: '#ff8833' },
  { name: 'purple', hex: '#bb66ff' },
];

// ── Brush sizes ──────────────────────────────────────────────────────────────
export const BRUSH_SIZES = [
  { label: 'S', size: 2  },
  { label: 'M', size: 4  },
  { label: 'L', size: 8  },
];

// ── Tools ────────────────────────────────────────────────────────────────────
export const TOOLS = [
  { id: 'pen',       label: 'Pen',       icon: '✏️'  },
  { id: 'rectangle', label: 'Rectangle', icon: '⬜' },
  { id: 'circle',    label: 'Circle',    icon: '⭕' },
  { id: 'line',      label: 'Line',      icon: '➖'  },
  { id: 'eraser',    label: 'Eraser',    icon: '🗑️'  },
];


export const useCanvasStore = create((set, get) => ({
  // ── Drawing settings ───────────────────────────────────────────────────
  currentTool:  'pen',
  currentColor: '#ffffff',
  brushSize:    4,

  // ── Feature toggles ───────────────────────────────────────────────────
  airDrawEnabled:  false,
  snapEnabled:     true,
  shapeEnabled:    true,

  // ── Connection state ──────────────────────────────────────────────────
  isConnected:    false,
  engineRunning:  false,

  // ── Gesture state per hand ────────────────────────────────────────────
  gestures: {},        // { Left: 'draw', Right: 'idle' }

  // ── Camera frame ──────────────────────────────────────────────────────
  cameraFrame: null,   // base64 JPEG string
  cameraFps:   0,

  // ── Notes ─────────────────────────────────────────────────────────────
  notes: typeof window !== 'undefined'
    ? localStorage.getItem('aasb_notes') || ''
    : '',
  aiResponse: '',
  aiLoading: false,

  // ── Notes panel visibility ────────────────────────────────────────────
  notesPanelOpen: true,

  // ── Actions ────────────────────────────────────────────────────────────

  setTool:       (tool)  => set({ currentTool: tool }),
  setColor:      (color) => set({ currentColor: color }),
  setBrushSize:  (size)  => set({ brushSize: size }),

  setAirDraw:    (on)    => set({ airDrawEnabled: on }),
  setSnap:       (on)    => set({ snapEnabled: on }),
  setShape:      (on)    => set({ shapeEnabled: on }),

  setConnected:  (val)   => set({ isConnected: val }),
  setEngineRunning: (val) => set({ engineRunning: val }),

  setGesture: (hand, gesture) => set((state) => ({
    gestures: { ...state.gestures, [hand]: gesture },
  })),

  setCameraFrame: (data, fps) => set({ cameraFrame: data, cameraFps: fps || 0 }),

  setNotes: (text) => {
    if (typeof window !== 'undefined') {
      localStorage.setItem('aasb_notes', text);
    }
    set({ notes: text });
  },

  setAiResponse: (text) => set({ aiResponse: text }),
  setAiLoading: (val) => set({ aiLoading: val }),

  toggleNotesPanel: () => set((s) => ({ notesPanelOpen: !s.notesPanelOpen })),
}));
