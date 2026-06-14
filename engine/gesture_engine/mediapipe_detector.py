"""
engine/gesture_engine/mediapipe_detector.py
============================================
AASB — Phase 2: MediaPipe Hands Detector (Dual-Hand + Handedness)
------------------------------------------------------------------
CHANGES from Phase 1:
    - num_hands increased from 1 → 2 (supports both left and right hands)
    - HandInfo namedtuple carries hand points + handedness label
    - draw_landmarks colour-codes left (cyan) vs right (orange) hand
    - get_index_tip / get_thumb_tip work on the new HandInfo structure

MEDIAPIPE TASKS API NOTE:
    We use vision.HandLandmarker (Tasks API, ≥0.10.x), NOT the deprecated
    mp.solutions.hands (Solutions API, removed in 0.10.x).

    result.handedness  →  list of lists of Category objects
        Category.category_name  →  "Left" | "Right"
        (Note: MediaPipe reports from the camera's perspective, which is
         already mirrored after cv2.flip(frame, 1), so Left/Right matches
         the user's anatomical hand correctly.)
"""

import os
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = os.path.join(os.path.dirname(__file__), "hand_landmarker.task")
MODEL_URL  = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)


def _ensure_model():
    """Download the hand landmark model if not already present (~8 MB)."""
    if not os.path.exists(MODEL_PATH):
        print("[AASB] Downloading hand landmark model (~8MB)...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        print("[AASB] Model downloaded.")


# ── Data structure returned per detected hand ──────────────────────────────

@dataclass
class HandInfo:
    """
    Container for one detected hand's data.

    Attributes:
        points:     Dict[landmark_index → (px, py)]  (21 landmarks)
        handedness: "Left" | "Right"
    """
    points: Dict[int, Tuple[int, int]]
    handedness: str   # "Left" or "Right"


# ── Landmark visual style ───────────────────────────────────────────────────

_COLORS = {
    "Left":  (0, 255, 200),   # cyan-green  (matches draw color)
    "Right": (0, 180, 255),   # orange-ish
}

# Standard 21-landmark hand skeleton connections
_CONNECTIONS = [
    (0, 1),  (1, 2),  (2, 3),  (3, 4),       # thumb
    (0, 5),  (5, 6),  (6, 7),  (7, 8),        # index
    (0, 9),  (9, 10), (10,11), (11,12),        # middle
    (0,13),  (13,14), (14,15), (15,16),        # ring
    (0,17),  (17,18), (18,19), (19,20),        # pinky
    (5, 9),  (9, 13), (13,17),                 # palm arch
]


class HandLandmarkDetector:
    """
    Wraps MediaPipe Tasks HandLandmarker for dual-hand detection.

    Supports up to 2 simultaneous hands.
    Returns a list of HandInfo objects (0, 1, or 2 elements).
    """

    def __init__(
        self,
        num_hands: int = 2,
        min_detection_confidence: float = 0.75,     # FIX 3: raised from 0.70
        min_presence_confidence:  float = 0.75,     # FIX 3: raised from 0.70
        min_tracking_confidence:  float = 0.70,     # FIX 3: kept at 0.70
    ):
        _ensure_model()
        
        # Store previous landmarks for smoothing (FIX 5)
        self._prev_landmarks = {}

        # ── Build detector options ─────────────────────────────────────────
        options = vision.HandLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
            num_hands=num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
            running_mode=vision.RunningMode.IMAGE,
            # running_mode=vision.RunningMode.VIDEO requires timestamps —
            # IMAGE mode is simpler and still works well at 30 FPS.
        )
        self.detector = vision.HandLandmarker.create_from_options(options)

    # ── Core detection ─────────────────────────────────────────────────────

    def detect(self, frame: np.ndarray) -> List[HandInfo]:
        """
        Run MediaPipe inference on a BGR frame.

        Args:
            frame: OpenCV BGR image (already flipped for mirror view).

        Returns:
            List of HandInfo (one per detected hand, up to num_hands).
        """
        rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.detector.detect(mp_img)

        hands: List[HandInfo] = []

        if not result.hand_landmarks:
            return hands

        h, w = frame.shape[:2]

        for i, hand_lms in enumerate(result.hand_landmarks):
            # ── Extract pixel coordinates ──────────────────────────────────
            points = {}
            for idx, lm in enumerate(hand_lms):
                px = int(lm.x * w)
                py = int(lm.y * h)
                # Clamp to frame bounds (prevents out-of-canvas draw calls)
                px = max(0, min(w - 1, px))
                py = max(0, min(h - 1, py))
                points[idx] = (px, py)

            # ── Extract handedness ─────────────────────────────────────────
            if result.handedness and i < len(result.handedness):
                # handedness[i] is a list of Category objects; take the top one
                handedness = result.handedness[i][0].category_name
            else:
                handedness = "Right"   # safe default

            # Flip label because frame is horizontally mirrored (cv2.flip in main.py)
            if handedness == "Left":
                handedness = "Right"
            elif handedness == "Right":
                handedness = "Left"

            # ── FIX 2: Landmark smoothing (weighted average with previous frame) ──
            # Key by hand index i (not handedness) so key is stable each frame
            hand_key = i
            if hand_key in self._prev_landmarks:
                prev_pts = self._prev_landmarks[hand_key]
                smoothed_points = {}
                for idx, (px, py) in points.items():
                    if idx in prev_pts:
                        prev_x, prev_y = prev_pts[idx]
                        # Apply 0.7*current + 0.3*previous weighted average
                        smooth_x = int(0.7 * px + 0.3 * prev_x)
                        smooth_y = int(0.7 * py + 0.3 * prev_y)
                        smoothed_points[idx] = (smooth_x, smooth_y)
                    else:
                        smoothed_points[idx] = (px, py)
                points = smoothed_points
            
            # Store current landmarks for next frame smoothing
            self._prev_landmarks[hand_key] = points.copy()

            hands.append(HandInfo(points=points, handedness=handedness))

        return hands

    # ── Rendering ──────────────────────────────────────────────────────────

    def draw_landmarks(self, frame: np.ndarray, hands: List[HandInfo]) -> np.ndarray:
        """
        Draw skeleton + keypoints for all detected hands onto frame.
        Left hand = cyan, Right hand = orange.
        """
        for hand in hands:
            color = _COLORS.get(hand.handedness, (200, 200, 200))
            pts   = hand.points

            # Draw skeleton bones
            for a, b in _CONNECTIONS:
                if a in pts and b in pts:
                    cv2.line(frame, pts[a], pts[b], color, 1, cv2.LINE_AA)

            # Draw landmark dots
            for idx, pt in pts.items():
                radius = 5 if idx in {4, 8, 12, 16, 20} else 3  # tips slightly larger
                cv2.circle(frame, pt, radius, color, -1)

        return frame

    # ── Accessors ──────────────────────────────────────────────────────────

    def get_index_tip(self, hand: HandInfo) -> Optional[Tuple[int, int]]:
        """Return index fingertip (landmark 8) pixel coordinate."""
        return hand.points.get(8)

    def get_thumb_tip(self, hand: HandInfo) -> Optional[Tuple[int, int]]:
        """Return thumb tip (landmark 4) pixel coordinate."""
        return hand.points.get(4)

    def close(self):
        """Release MediaPipe resources."""
        self.detector.close()