# engine/gesture_engine/gesture_classifier.py

import math
import numpy as np

# ── MediaPipe landmark indices ────────────────────────────────────────────────
WRIST      = 0
THUMB_CMC  = 1; THUMB_MCP = 2; THUMB_IP  = 3; THUMB_TIP  = 4
INDEX_MCP  = 5; INDEX_PIP = 6; INDEX_DIP = 7; INDEX_TIP  = 8
MIDDLE_MCP = 9; MIDDLE_PIP=10; MIDDLE_DIP=11; MIDDLE_TIP =12
RING_MCP   =13; RING_PIP  =14; RING_DIP  =15; RING_TIP   =16
PINKY_MCP  =17; PINKY_PIP =18; PINKY_DIP =19; PINKY_TIP  =20


def _dist(a, b):
    return math.dist(a, b)


def _angle(a, b, c):
    """
    Angle at point B formed by A-B-C.
    Returns 0-180 degrees.
    """
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)

    norm_ba = np.linalg.norm(ba)
    norm_bc = np.linalg.norm(bc)
    if norm_ba == 0 or norm_bc == 0:
        return 0.0

    cosine_angle = np.dot(ba, bc) / (norm_ba * norm_bc)
    angle = np.arccos(np.clip(cosine_angle, -1.0, 1.0))
    return float(np.degrees(angle))


def classify_gesture(hand_info):
    """
    Classify hand gesture into 'draw', 'erase', or 'idle'.

    Returns:
        (gesture_name: str, confidence: float)

    GESTURE RULES
    ─────────────
    ERASE (closed fist) — ALL 5 conditions must be true:
      1. index PIP angle  < 115°   (index tightly curled)
      2. middle PIP angle < 115°   (middle tightly curled)
      3. ring PIP angle   < 115°   (ring tightly curled)
      4. pinky PIP angle  < 115°   (pinky tightly curled)
      5. thumb_tip close to index_mcp:
            dist(thumb_tip, index_mcp) < hand_scale * 0.6
            where hand_scale = dist(wrist, middle_mcp)

    DRAW (index pointer) — ALL 5 conditions must be true:
      1. index PIP angle  > 145°   (index clearly extended)
      2. middle PIP angle < 125°   (middle curled)
      3. ring PIP angle   < 125°   (ring curled)
      4. pinky PIP angle  < 125°   (pinky curled)
      5. index tip ABOVE index MCP on screen:
            points[INDEX_TIP][y] < points[INDEX_MCP][y] + 20
            (prevents horizontal index finger from triggering draw)

    IDLE — everything else.
    """
    points = hand_info.points if hasattr(hand_info, 'points') else hand_info
    if not points:
        return 'idle', 0.0

    # ── PIP angles (MCP–PIP–TIP) — robust to landmark noise ─────────────────
    angle_index  = _angle(points[INDEX_MCP],  points[INDEX_PIP],  points[INDEX_TIP])
    angle_middle = _angle(points[MIDDLE_MCP], points[MIDDLE_PIP], points[MIDDLE_TIP])
    angle_ring   = _angle(points[RING_MCP],   points[RING_PIP],   points[RING_TIP])
    angle_pinky  = _angle(points[PINKY_MCP],  points[PINKY_PIP],  points[PINKY_TIP])

    # ── Hand scale (wrist → middle MCP distance) ──────────────────────────────
    # Used to normalise thumb_close threshold — hand scale varies with camera distance.
    hand_scale = _dist(points[WRIST], points[MIDDLE_MCP])
    hand_scale = max(hand_scale, 1.0)   # guard divide-by-zero

    # ── ERASE — tight fist with thumb tucked ──────────────────────────────────
    # FIX 1: All 4 fingers need PIP < 115 (tighter than old < 125)
    # plus thumb_tip close to index knuckle (thumb tucked into fist).
    FIST_CURL_THRESH = 115   # degrees: all fingers must be at least this curled

    index_curled  = angle_index  < FIST_CURL_THRESH
    middle_curled = angle_middle < FIST_CURL_THRESH
    ring_curled   = angle_ring   < FIST_CURL_THRESH
    pinky_curled  = angle_pinky  < FIST_CURL_THRESH
    thumb_close   = _dist(points[THUMB_TIP], points[INDEX_MCP]) < hand_scale * 0.6

    if index_curled and middle_curled and ring_curled and pinky_curled and thumb_close:
        avg_angle = (angle_index + angle_middle + angle_ring + angle_pinky) / 4.0
        # Confidence: 0 at threshold, rises as fingers curl tighter
        conf = max(0.0, min(1.0, (FIST_CURL_THRESH - avg_angle) / FIST_CURL_THRESH))
        # Also factor in thumb closeness
        thumb_conf = max(0.0, min(1.0,
            1.0 - _dist(points[THUMB_TIP], points[INDEX_MCP]) / (hand_scale * 0.6)))
        return 'erase', float((conf + thumb_conf) / 2.0)

    # ── DRAW — index extended upward, other fingers curled ───────────────────
    # FIX 2: Added y-coordinate guard — tip must be above (lower y) than MCP + 20px.
    # This rejects a horizontally-held index finger that could fake a pointer.
    DRAW_EXTEND_THRESH = 145  # degrees: index must be at least this straight
    DRAW_CURL_THRESH   = 125  # degrees: other fingers must be curled below this

    index_extended = angle_index  > DRAW_EXTEND_THRESH
    mid_curled_d   = angle_middle < DRAW_CURL_THRESH
    ring_curled_d  = angle_ring   < DRAW_CURL_THRESH
    pinky_curled_d = angle_pinky  < DRAW_CURL_THRESH
    # y is measured top-to-bottom: smaller y = higher on screen
    # tip must be meaningfully above knuckle (not horizontal)
    tip_above_mcp  = points[INDEX_TIP][1] < points[INDEX_MCP][1] + 20

    if index_extended and mid_curled_d and ring_curled_d and pinky_curled_d and tip_above_mcp:
        idx_conf   = max(0.0, min(1.0, (angle_index - DRAW_EXTEND_THRESH) / 25.0))
        avg_others = (angle_middle + angle_ring + angle_pinky) / 3.0
        curl_conf  = max(0.0, min(1.0, (DRAW_CURL_THRESH - avg_others) / DRAW_CURL_THRESH))
        conf       = (idx_conf + curl_conf) / 2.0
        return 'draw', float(conf)

    # ── IDLE — no clear gesture ───────────────────────────────────────────────
    return 'idle', 1.0