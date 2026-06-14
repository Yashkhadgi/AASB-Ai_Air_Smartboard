"""
engine/main.py
===============
AASB — Main Engine Loop (Dual-Mode: GUI + Headless)

This is the core hand-tracking + drawing pipeline. It supports two modes:

  GUI mode (default):
      Opens an OpenCV window for local debugging.
      Press Q to quit, C to clear, S to toggle stabilizer, etc.

  Headless mode (--headless):
      No OpenCV window. Connects to the backend via WebSocket and
      streams all events (strokes, gestures, camera frames) to the
      browser. This is the production mode.

Architecture (headless):
    Camera → MediaPipe → GestureClassifier → StrokeEngine → WebSocket → Backend → Browser
                                                              ↑
                                                   Camera frame (base64 JPEG, ~10 FPS)
"""

import sys
import os
import time
import math
import argparse
import base64
import json
import threading
import queue
import asyncio

import cv2
import numpy as np

# Ensure engine/ is on the path so submodule imports work
sys.path.insert(0, os.path.dirname(__file__))

from gesture_engine.mediapipe_detector import HandLandmarkDetector
from gesture_engine.gesture_classifier import classify_gesture
from preprocessing.adaptive_filter import AdaptivePreprocessor
from stroke_engine.kalman_filter import StrokeKalmanFilter
from stroke_engine.spline_smoother import SplineBuffer
from stroke_engine.snap_engine import SnapEngine
from shape_engine.shape_recognizer import ShapeRecognizer
from shape_engine.shape_corrector import ShapeCorrector
from evaluation.metrics import FPSCounter, LatencyTracker, GestureAccuracy, StrokeQualityIndex
from evaluation.logger import EvaluationLogger


# ── Constants ─────────────────────────────────────────────────────────────────

CANVAS_H, CANVAS_W = 480, 640
DRAW_COLOR    = (0, 255, 180)   # BGR: cyan-green
ERASE_RADIUS  = 40              # fallback static radius (overridden dynamically)
BRUSH_RADIUS  = 3
MIN_MOVE_RAW  = 0               # draw even tiny movements

# FIX 4: Dynamic erase radius bounds
ERASE_RADIUS_MIN = 25
ERASE_RADIUS_MAX = 60

# FIX 7: Frames to suppress draw after erase gesture
ERASE_COOLDOWN_FRAMES = 8

# Palm landmarks used to compute palm center for eraser tracking (FIX 3)
_PALM_LANDMARKS = [0, 1, 5, 9, 13, 17]

# Camera frame streaming config (headless mode)
CAMERA_FRAME_INTERVAL = 0.2   # seconds (5 FPS = 200ms, camera frames only)
CAMERA_THUMB_W        = 160   # thumbnail width for base64 encoding
CAMERA_THUMB_H        = 120   # thumbnail height
JPEG_QUALITY          = 40    # JPEG compression quality (0-100, heavily compressed)
STROKE_BATCH_WINDOW   = 0.016 # 16ms: collect points then send as batch

GESTURE_COLORS = {
    'draw':   (0, 255, 180),
    'erase':  (0, 80, 255),
    'select': (255, 200, 0),
    'idle':   (120, 120, 120),
}

# FIX 5: Asymmetric gesture smoothing — easy to enter draw, very hard to exit
GESTURE_ENTER_FRAMES     = 5      # frames to enter any gesture
GESTURE_EXIT_DRAW_FRAMES = 15     # FIX 5: frames to EXIT draw (raised from 12)

WS_BACKEND_URL = "ws://localhost:8000/ws/engine"


# ── WebSocket Client (Headless Mode) ─────────────────────────────────────────

class WebSocketSender:
    """
    Non-blocking WebSocket sender that runs in a background thread.
    Messages are queued and sent asynchronously so the main loop
    never blocks on network I/O.
    """

    def __init__(self, url: str):
        self.url = url
        self.queue: queue.Queue = queue.Queue(maxsize=500)
        self._connected = False
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        """Start the background sender thread."""
        self._thread.start()

    def send(self, msg: dict):
        """Queue a message for sending (non-blocking, drops if full)."""
        try:
            self.queue.put_nowait(msg)
        except queue.Full:
            pass  # drop oldest frames to prevent memory buildup

    def stop(self):
        """Signal the sender to shut down."""
        self._stop = True
        self.queue.put(None)  # wake up the thread

    @property
    def connected(self) -> bool:
        return self._connected

    def _run(self):
        """Background thread: connect and send messages."""
        import asyncio
        asyncio.run(self._async_run())

    async def _async_run(self):
        """Async WebSocket connection loop with auto-reconnect."""
        try:
            import websockets
        except ImportError:
            print("[Engine] websockets not installed. Run: pip install websockets")
            return

        while not self._stop:
            try:
                async with websockets.connect(self.url) as ws:
                    self._connected = True
                    print(f"[Engine] Connected to backend at {self.url}")
                    while not self._stop:
                        msg = self.queue.get()
                        if msg is None:
                            return
                        await ws.send(json.dumps(msg))
            except Exception as e:
                self._connected = False
                if not self._stop:
                    print(f"[Engine] WebSocket disconnected ({e}), reconnecting in 2s...")
                    await asyncio.sleep(2)


class CameraFrameEncoder(threading.Thread):
    """
    Background thread to encode and send camera frames,
    ensuring that expensive image resizing, JPEG compression,
    and base64-encoding do not block gesture classification
    or stroke rendering in the main loop.
    """
    def __init__(self, ws_sender):
        super().__init__(daemon=True)
        self.ws_sender = ws_sender
        self.queue = queue.Queue(maxsize=1)
        self._stop = False

    def queue_frame(self, frame: np.ndarray, fps: float):
        """Keep only the latest frame to prevent queue buildup."""
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break
        self.queue.put((frame.copy(), fps))

    def stop(self):
        self._stop = True
        self.queue.put(None)

    def run(self):
        while not self._stop:
            item = self.queue.get()
            if item is None:
                break
            frame, fps = item
            try:
                frame_b64 = encode_camera_frame(frame)
                self.ws_sender.send({
                    "type": "camera_frame",
                    "data": frame_b64,
                    "fps": round(fps, 1),
                })
            except Exception as e:
                print(f"[Engine] Camera frame encoding failed: {e}")


# ── Gesture Smoother ──────────────────────────────────────────────────────────

class GestureSmoother:
    """
    Temporal smoothing for gesture classification with asymmetric thresholds.
    - Easy to enter DRAW: requires GESTURE_ENTER_FRAMES
    - Hard to exit DRAW: requires GESTURE_EXIT_DRAW_FRAMES
    - All other transitions: use GESTURE_ENTER_FRAMES
    
    This prevents accidental stroke interruption from flicker.
    """

    def __init__(self, enter_frames=GESTURE_ENTER_FRAMES, 
                 exit_draw_frames=GESTURE_EXIT_DRAW_FRAMES, 
                 hold_time=0.15):
        self.enter_frames = enter_frames
        self.exit_draw_frames = exit_draw_frames
        self.hold_time = hold_time
        self.current = 'idle'
        self.candidate = 'idle'
        self.count = 0
        self.first_seen_time = 0.0

    def update(self, raw: str, confidence: float) -> str:
        if confidence < 0.6:
            raw = self.current

        now = time.time()

        if raw == self.candidate:
            self.count += 1
        else:
            self.candidate = raw
            self.count = 1
            self.first_seen_time = now

        # FIX 2: Asymmetric smoothing
        # If currently in 'draw' and switching away from 'draw', require more frames
        if self.current == 'draw' and raw != 'draw':
            threshold = self.exit_draw_frames
        else:
            threshold = self.enter_frames

        time_held = now - self.first_seen_time
        if self.count >= threshold and time_held >= self.hold_time:
            self.current = self.candidate

        return self.current


# ── Per-Hand State ────────────────────────────────────────────────────────────

class HandState:
    """Tracks drawing state for a single hand (left or right)."""

    def __init__(self, label: str):
        self.label = label
        # Per-hand Kalman tuning for better accuracy
        # Lower sensor_noise = more trust in measurement = follows finger closer
        if label == "Left":
            sensor_noise = 6.0
        else:
            sensor_noise = 10.0

        self.kalman = StrokeKalmanFilter(dt=1.0, sensor_noise=sensor_noise, process_noise_pos=0.8)
        self.spline = SplineBuffer(window=8, s=0.8, k=3)
        self.smoother = GestureSmoother()
        self.prev_pt = None
        self.drawing = False
        self.stroke_pts = []
        self.pending_points = []
        self.last_send_time = 0.0
        # FIX 5: flag set while actively drawing, cleared on erase transition
        self.was_drawing = False
        # FIX 7: countdown frames to suppress draw immediately after erase
        self.erase_cooldown = 0

    def begin_stroke(self, pt):
        self.kalman.reset(initial_pos=pt)
        self.spline.clear()
        self.prev_pt = pt
        self.drawing = True
        self.was_drawing = True
        self.stroke_pts = [pt]
        self.pending_points = []
        self.last_send_time = time.time()

    def end_stroke(self, ws_sender=None):
        pts = list(self.stroke_pts)
        self.prev_pt = None
        self.drawing = False
        self.stroke_pts = []

        # Flush any remaining pending points IMMEDIATELY (stroke priority > camera)
        if ws_sender and self.pending_points:
            ws_sender.send({
                "type": "strokes",
                "points": list(self.pending_points),
                "hand": self.label,
            })
            self.pending_points.clear()

        return pts

    def filter(self, raw_pt):
        filtered = self.kalman.update(raw_pt)
        self.spline.push(filtered)
        return filtered


# ── Palm / Eraser Helpers ─────────────────────────────────────────────────────

def get_palm_center(hand_points: dict) -> tuple:
    """
    FIX 3: Compute stable palm center for eraser tracking.
    Uses the average of wrist + base knuckles (landmarks 0,1,5,9,13,17).
    This stays centred on the closed fist even when finger tips move.
    """
    xs = [hand_points[i][0] for i in _PALM_LANDMARKS if i in hand_points]
    ys = [hand_points[i][1] for i in _PALM_LANDMARKS if i in hand_points]
    if not xs:
        return (0, 0)
    return (int(sum(xs) / len(xs)), int(sum(ys) / len(ys)))


def get_dynamic_erase_radius(hand_points: dict) -> int:
    """
    FIX 4: Dynamic erase radius proportional to hand size.
    hand_scale = dist(wrist, middle_mcp); radius = 40% of that.
    Clamped to [ERASE_RADIUS_MIN, ERASE_RADIUS_MAX].
    """
    if 0 not in hand_points or 9 not in hand_points:
        return ERASE_RADIUS
    scale = math.dist(hand_points[0], hand_points[9])
    radius = int(scale * 0.4)
    return max(ERASE_RADIUS_MIN, min(ERASE_RADIUS_MAX, radius))


# ── Drawing Helpers ───────────────────────────────────────────────────────────

def draw_stroke(canvas, state, raw_pt, stabilizer_on, ws_sender=None,
                debug_frame=None):
    """Process a single draw point: filter → render → send (STROKE PRIORITY)."""
    cur_pt = state.filter(raw_pt) if stabilizer_on else raw_pt

    if debug_frame is not None:
        cv2.circle(debug_frame, raw_pt, 5, (0, 0, 255), -1)
        cv2.circle(debug_frame, cur_pt, 5, (0, 255, 0), -1)

    state.stroke_pts.append(cur_pt)

    if state.prev_pt is None:
        state.prev_pt = cur_pt
        # Add the start point
        state.pending_points.append({
            "x": int(cur_pt[0]),
            "y": int(cur_pt[1]),
            "color": None,
            "size": None
        })
        state.last_send_time = time.time()
        return

    # FIX 6: Velocity-based adaptive drawing
    distance = math.dist(state.prev_pt, cur_pt)
    
    # Skip drawing if nearly stationary (prevents dots when holding still)
    if distance < 1.5:  # FIX 6: tightened from 2
        return
    
    # Reset stroke if jumped too far (prevents wild lines from landmark glitches)
    if distance > 60:   # FIX 6: tightened from 80
        state.end_stroke(ws_sender=ws_sender)
        return

    if distance < MIN_MOVE_RAW:
        return

    # Draw on local canvas (used in GUI mode) — non-blocking
    cv2.line(canvas, state.prev_pt, cur_pt,
             DRAW_COLOR, BRUSH_RADIUS, cv2.LINE_AA)

    # Accumulate point for batching (no blocking I/O)
    state.pending_points.append({
        "x": int(cur_pt[0]),
        "y": int(cur_pt[1]),
        "color": None,
        "size": None
    })

    # Send batch if 16ms window elapsed (STROKE BATCHING: 10x fewer messages)
    now = time.time()
    if ws_sender and (now - state.last_send_time) >= STROKE_BATCH_WINDOW:
        ws_sender.send({
            "type": "strokes",
            "points": list(state.pending_points),
            "hand": state.label,
        })
        state.pending_points.clear()
        state.last_send_time = now

    state.prev_pt = cur_pt


def process_completed_stroke(canvas, stroke_pts, snap_enabled, shape_enabled,
                             eval_logger=None, ws_sender=None):
    """
    Called when a stroke ends. Applies snap and shape correction.
    """
    if len(stroke_pts) < 5:
        return

    if eval_logger:
        sqi = StrokeQualityIndex.calculate(stroke_pts)
        eval_logger.log_stroke(sqi)

    # ── Shape correction ──────────────────────────────────────────────────
    if shape_enabled:
        result = ShapeRecognizer.recognize(stroke_pts)
        if result['shape'] in ('circle', 'rectangle', 'triangle'):
            x, y, w, h = result['bbox']
            pad = 10
            roi = canvas[max(0, y - pad):y + h + pad,
                         max(0, x - pad):x + w + pad]
            roi[:] = 0
            # FIX 8: Pass approx_points so corrector uses real detected corners
            ShapeCorrector.correct(
                canvas,
                result['shape'],
                result['bbox'],
                DRAW_COLOR,
                thickness=3,
                approx_points=result.get('approx_points'),
            )
            print(f"[AASB] Shape corrected: {result['shape']}")
            if ws_sender:
                ws_sender.send({
                    "type": "shape_corrected",
                    "shape": result['shape'],
                    "bbox": list(result['bbox']),
                })
            return

    # ── Straight line snap ────────────────────────────────────────────────
    if snap_enabled:
        snap = SnapEngine.analyze(stroke_pts)
        if snap['is_straight']:
            pts_arr = np.array(stroke_pts, dtype=np.int32).reshape(-1, 1, 2)
            # Erase the original wobbly stroke
            cv2.polylines(canvas, [pts_arr], False, (0, 0, 0), BRUSH_RADIUS + 4)
            p1, p2 = snap['snapped_points']
            angle  = snap.get('snapped_angle', 0)

            # FIX 4: Arrow detection — render with arrowhead if tail turn detected
            if snap.get('is_arrow', False):
                cv2.arrowedLine(canvas, p1, p2, DRAW_COLOR,
                                BRUSH_RADIUS + 1, cv2.LINE_AA,
                                tipLength=0.15)
                print(f"[AASB] Arrow snapped: {snap['original_angle']:.1f}° → {angle}°")
                if ws_sender:
                    ws_sender.send({
                        "type": "snap_arrow",
                        "p1": list(p1),
                        "p2": list(p2),
                    })
            else:
                cv2.line(canvas, p1, p2, DRAW_COLOR, BRUSH_RADIUS + 1, cv2.LINE_AA)
                print(f"[AASB] Snapped: {snap['original_angle']:.1f}° → {angle}°")
                if ws_sender:
                    ws_sender.send({
                        "type": "snap_line",
                        "p1": list(p1),
                        "p2": list(p2),
                    })


# ── HUD (GUI mode only) ──────────────────────────────────────────────────────

def _draw_confidence_bar(frame, x: int, y: int, confidence: float,
                         color: tuple, width: int = 60) -> None:
    """
    FIX 6: Draw a compact filled+empty bar showing gesture confidence.
    Example: ██████░░ 78%
    """
    filled = int(width * confidence)
    # Background (dark grey)
    cv2.rectangle(frame, (x, y - 8), (x + width, y), (50, 50, 50), -1)
    # Filled portion
    if filled > 0:
        cv2.rectangle(frame, (x, y - 8), (x + filled, y), color, -1)
    # Percentage label
    pct = int(confidence * 100)
    cv2.putText(frame, f"{pct}%",
                (x + width + 4, y - 1), cv2.FONT_HERSHEY_SIMPLEX, 0.32,
                color, 1, cv2.LINE_AA)


def draw_hud(frame, gestures, fps, point_count, stabilizer_on,
             snap_on, shape_on, debug, confidences=None):
    """
    FIX 6: Enhanced HUD with per-gesture confidence bars.
    confidences: dict {label: float} matching gestures dict.
    """
    y = 36
    for label, gesture in gestures.items():
        color = GESTURE_COLORS.get(gesture, (200, 200, 200))
        cv2.putText(frame, f"{label}: {gesture.upper()}",
                    (16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2, cv2.LINE_AA)
        # Confidence bar immediately to the right of the gesture label
        if confidences and label in confidences:
            _draw_confidence_bar(frame, 165, y, confidences[label], color, width=60)
        y += 28

    cv2.putText(frame, f"FPS: {fps:.1f}",
                (16, y + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (200, 200, 200), 1, cv2.LINE_AA)
    cv2.putText(frame, f"Pts: {point_count}",
                (16, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (200, 200, 200), 1, cv2.LINE_AA)

    stab_c = (0, 220, 100) if stabilizer_on else (100, 100, 220)
    cv2.putText(frame, f"Stab:{'ON' if stabilizer_on else 'OFF'}  "
                       f"Snap:{'ON' if snap_on else 'OFF'}  "
                       f"Shape:{'ON' if shape_on else 'OFF'}",
                (16, y + 42), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                stab_c, 1, cv2.LINE_AA)

    if debug:
        cv2.putText(frame, "DEBUG", (CANVAS_W - 90, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)

    cv2.putText(frame, "Q:quit C:clear S:stab N:snap H:shape D:debug",
                (16, CANVAS_H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                (120, 120, 120), 1)


# ── Camera Frame Encoder (Headless) ──────────────────────────────────────────

def encode_camera_frame(frame: np.ndarray) -> str:
    """
    Resize frame to thumbnail, JPEG-compress, and base64-encode.
    Returns a base64 string suitable for embedding in a data URI.
    """
    thumb = cv2.resize(frame, (CAMERA_THUMB_W, CAMERA_THUMB_H))
    _, buf = cv2.imencode('.jpg', thumb, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    return base64.b64encode(buf).decode('ascii')


# ── Main Loop ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AASB Hand-Tracking Engine")
    parser.add_argument("--headless", action="store_true",
                        help="Run without OpenCV window (production mode)")
    parser.add_argument("--gui", action="store_true",
                        help="Force GUI mode with OpenCV window")
    parser.add_argument("--no-camera", action="store_true",
                        help="Run without camera (testing/mock mode)")
    args = parser.parse_args()

    headless = args.headless and not args.gui

    # ── WebSocket sender (headless mode) ──────────────────────────────────
    ws_sender = None
    camera_encoder = None
    if headless:
        ws_sender = WebSocketSender(WS_BACKEND_URL)
        ws_sender.start()
        camera_encoder = CameraFrameEncoder(ws_sender)
        camera_encoder.start()
        print("[Engine] Running in HEADLESS mode (no OpenCV window).")
    else:
        print("[Engine] Running in GUI mode.")

    # ── Camera ────────────────────────────────────────────────────────────
    cap = None
    if not args.no_camera:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[WARN] Camera could not be opened. Falling back to no-camera mode.")
            cap = None
        else:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, CANVAS_W)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CANVAS_H)
            cap.set(cv2.CAP_PROP_FPS, 30)

    if cap is None:
        print("[Engine] No-camera mode. Generating blank frames.")

    # ── Components ────────────────────────────────────────────────────────
    detector = HandLandmarkDetector(num_hands=2)
    preprocessor = AdaptivePreprocessor()

    hand_states = {
        "Left":  HandState("Left"),
        "Right": HandState("Right"),
    }

    canvas        = np.zeros((CANVAS_H, CANVAS_W, 3), dtype=np.uint8)
    point_count   = 0
    stabilizer_on = True
    snap_on       = True
    shape_on      = True
    debug         = False
    fps           = 30.0

    fps_counter   = FPSCounter()
    latency_track = LatencyTracker()
    gesture_acc   = GestureAccuracy()
    eval_logger   = EvaluationLogger()

    last_camera_send   = 0.0
    last_gesture_state = {}
    # FIX 6: Track raw confidence for HUD display
    gesture_confidences = {}   # {label: float}

    mode_label = "HEADLESS" if headless else "GUI"
    print(f"[AASB] Engine running ({mode_label}). Phase 3 features active.")
    if not headless:
        print("  Q=quit C=clear S=stabilizer N=snap H=shape D=debug")

    # ── Main loop ─────────────────────────────────────────────────────────
    try:
        while True:
            latency_track.start()

            # ── Read frame ────────────────────────────────────────────────
            if cap:
                ret, frame = cap.read()
                if not ret:
                    break
                frame = cv2.flip(frame, 1)
            else:
                frame = np.zeros((CANVAS_H, CANVAS_W, 3), dtype=np.uint8)

            frame = preprocessor.process(frame)

            # ── Detect hands ──────────────────────────────────────────────
            hands = detector.detect(frame)
            frame = detector.draw_landmarks(frame, hands)
            detected_labels = {h.handedness for h in hands}
            active_gestures = {}

            for hand in hands:
                label   = hand.handedness
                state   = hand_states[label]
                raw_gesture_name, confidence = classify_gesture(hand)
                gesture = state.smoother.update(raw_gesture_name, confidence)
                active_gestures[label] = gesture

                # FIX 6: Store confidence for HUD bar
                gesture_confidences[label] = confidence

                gesture_acc.update(raw_gesture_name, gesture)

                # ── Send gesture state changes ────────────────────────────
                if ws_sender and last_gesture_state.get(label) != gesture:
                    ws_sender.send({
                        "type": "gesture",
                        "hand": label,
                        "gesture": gesture,
                        "confidence": round(confidence, 2),
                    })
                    last_gesture_state[label] = gesture

                tip = detector.get_index_tip(hand)
                if tip is None:
                    if state.drawing:
                        pts = state.end_stroke(ws_sender=ws_sender)
                        state.was_drawing = False
                        # Size guards — skip tiny/short strokes
                        if len(pts) >= 20:
                            xs = [p[0] for p in pts]
                            ys = [p[1] for p in pts]
                            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
                            if bbox_area >= 1500:
                                process_completed_stroke(
                                    canvas, pts, snap_on, shape_on, eval_logger, ws_sender)
                        if ws_sender:
                            ws_sender.send({"type": "end_stroke", "hand": label})
                    continue

                # ── DRAW ─────────────────────────────────────────────────
                if gesture == 'draw':
                    # FIX 7: Skip drawing during erase cooldown
                    if state.erase_cooldown > 0:
                        state.erase_cooldown -= 1
                        # FIX 6: show fingertip dot even in cooldown (visual only)
                        cv2.circle(frame, tip, 5, (80, 80, 80), -1, cv2.LINE_AA)
                    else:
                        if not state.drawing:
                            state.begin_stroke(tip)
                        draw_stroke(canvas, state, tip, stabilizer_on,
                                    ws_sender=ws_sender,
                                    debug_frame=frame if debug else None)
                        point_count += 1
                        # FIX 6: filled circle at fingertip for DRAW mode
                        cv2.circle(frame, tip, 5, DRAW_COLOR, -1, cv2.LINE_AA)
                        cv2.circle(frame, tip, 8, DRAW_COLOR, 1, cv2.LINE_AA)

                # ── ERASE ────────────────────────────────────────────────
                elif gesture == 'erase':
                    # FIX 5: Smooth draw→erase transition — close any open stroke first
                    if state.was_drawing or state.drawing:
                        pts = state.end_stroke(ws_sender=ws_sender)
                        state.was_drawing = False
                        # Size guards — skip tiny/short strokes
                        if len(pts) >= 20:
                            xs = [p[0] for p in pts]
                            ys = [p[1] for p in pts]
                            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
                            if bbox_area >= 1500:
                                process_completed_stroke(
                                    canvas, pts, snap_on, shape_on, eval_logger, ws_sender)
                        if ws_sender:
                            ws_sender.send({"type": "end_stroke", "hand": label})

                    # FIX 3: Use palm center for eraser position (stable on closed fist)
                    palm_pt = get_palm_center(hand.points)

                    # FIX 4: Dynamic radius based on hand scale
                    erase_r = get_dynamic_erase_radius(hand.points)

                    # Erase on canvas
                    cv2.circle(canvas, palm_pt, erase_r, (0, 0, 0), -1)

                    # FIX 6: Eraser visual — circle outline + crosshair at palm center
                    erase_color = (0, 80, 255)   # BGR: orange-red
                    cv2.circle(frame, palm_pt, erase_r, erase_color, 2, cv2.LINE_AA)
                    # Crosshair lines inside the circle
                    ch = erase_r // 3
                    cv2.line(frame,
                             (palm_pt[0] - ch, palm_pt[1]),
                             (palm_pt[0] + ch, palm_pt[1]),
                             erase_color, 1, cv2.LINE_AA)
                    cv2.line(frame,
                             (palm_pt[0], palm_pt[1] - ch),
                             (palm_pt[0], palm_pt[1] + ch),
                             erase_color, 1, cv2.LINE_AA)

                    # FIX 7: Start erase cooldown so draw doesn't fire immediately
                    state.erase_cooldown = ERASE_COOLDOWN_FRAMES

                    if ws_sender:
                        ws_sender.send({
                            "type": "erase",
                            "x": int(palm_pt[0]),
                            "y": int(palm_pt[1]),
                            "radius": erase_r,
                        })

                # ── IDLE / OTHER ──────────────────────────────────────────
                else:
                    if state.drawing:
                        pts = state.end_stroke(ws_sender=ws_sender)
                        state.was_drawing = False
                        # Size guards — skip tiny/short strokes
                        if len(pts) >= 20:
                            xs = [p[0] for p in pts]
                            ys = [p[1] for p in pts]
                            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
                            if bbox_area >= 1500:
                                process_completed_stroke(
                                    canvas, pts, snap_on, shape_on, eval_logger, ws_sender)
                        if ws_sender:
                            ws_sender.send({"type": "end_stroke", "hand": label})
                    # Tick down cooldown even in idle
                    if state.erase_cooldown > 0:
                        state.erase_cooldown -= 1

            # ── Handle hands that disappeared ─────────────────────────────
            for label, state in hand_states.items():
                if label not in detected_labels:
                    if state.drawing:
                        pts = state.end_stroke(ws_sender=ws_sender)
                        state.was_drawing = False
                        # Size guards — skip tiny/short strokes
                        if len(pts) >= 20:
                            xs = [p[0] for p in pts]
                            ys = [p[1] for p in pts]
                            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
                            if bbox_area >= 1500:
                                process_completed_stroke(
                                    canvas, pts, snap_on, shape_on, eval_logger, ws_sender)
                        if ws_sender:
                            ws_sender.send({"type": "end_stroke", "hand": label})

            # ── Composite canvas onto frame (for display) ─────────────────
            mask = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
            _, mask = cv2.threshold(mask, 1, 255, cv2.THRESH_BINARY)
            frame[mask == 255] = canvas[mask == 255]

            # ── Metrics ───────────────────────────────────────────────────
            fps = fps_counter.update()
            latency = latency_track.end()
            eval_logger.log_frame(fps, latency, gesture_acc.get_accuracy())

            # ── Send camera frame (headless, throttled background thread) ─
            now = time.time()
            if ws_sender and (now - last_camera_send) >= CAMERA_FRAME_INTERVAL:
                if camera_encoder:
                    camera_encoder.queue_frame(frame, fps)
                last_camera_send = now

            # ── GUI mode: display + keyboard ──────────────────────────────
            if not headless:
                # FIX 6: Pass gesture_confidences for confidence bar in HUD
                draw_hud(frame, active_gestures, fps, point_count,
                         stabilizer_on, snap_on, shape_on, debug,
                         confidences=gesture_confidences)
                cv2.imshow("AASB — Engine", frame)

                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('c'):
                    canvas[:] = 0
                    point_count = 0
                    for s in hand_states.values():
                        s.end_stroke()
                elif key == ord('s'):
                    stabilizer_on = not stabilizer_on
                elif key == ord('n'):
                    snap_on = not snap_on
                    print(f"[AASB] Snap: {'ON' if snap_on else 'OFF'}")
                elif key == ord('h'):
                    shape_on = not shape_on
                    print(f"[AASB] Shape: {'ON' if shape_on else 'OFF'}")
                elif key == ord('d'):
                    debug = not debug
            else:
                # Headless: ~30 FPS pacing (no waitKey)
                time.sleep(0.001)

    except KeyboardInterrupt:
        print("\n[Engine] Interrupted.")

    # ── Cleanup ───────────────────────────────────────────────────────────
    eval_logger.save()

    if camera_encoder:
        camera_encoder.stop()

    if ws_sender:
        ws_sender.stop()

    detector.close()
    if cap:
        cap.release()

    if not headless:
        cv2.destroyAllWindows()

    print("[Engine] Shutdown complete.")


if __name__ == "__main__":
    main()