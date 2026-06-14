# engine/stroke_engine/snap_engine.py

"""
engine/stroke_engine/snap_engine.py
=====================================
AASB Phase 3 — Smart Snap Engine
----------------------------------
Automatically snaps completed strokes to:
  - Straight lines at 0°, 45°, 90°, 135°
  - Arrows: straight body segment + sharp direction change at tail end
  - Triggered when stroke body is "straight enough" (low deviation)

ALGORITHM:
  1. Take all points of completed stroke
  2. Split into body (first 80%) and tail (last 20%)
  3. Fit a straight line from body_start → body_end
  4. Check max deviation of body points from that line
  5. If body deviation < threshold → body is "straight"
  6. If body straight + tail angle change > 30° → arrow
  7. Snap angle to nearest 45° increment
  8. Return 2 clean endpoints for the snapped line

ARROW DETECTION:
  - Body (first 80%) must be straight (low deviation from body start→end)
  - If angle between body direction and tail direction > 30 degrees → arrow
  - Render using cv2.arrowedLine() for clean arrow head
"""

import numpy as np
import math
from typing import List, Tuple, Optional

Point = Tuple[int, int]


class SnapEngine:

    # If max deviation from straight line is less than this
    # (as % of stroke length) → consider it a straight line
    STRAIGHTNESS_THRESHOLD = 0.12   # 12% of stroke length

    # Snap angles in degrees
    SNAP_ANGLES = [0, 45, 90, 135, 180]

    # FIX 4: Arrow detection — minimum angle change (degrees) to classify as arrow
    ARROW_ANGLE_THRESHOLD = 30.0  # degrees
    # Fraction of tail stroke used to detect direction change
    ARROW_TAIL_FRACTION   = 0.20  # last 20% of points

    @staticmethod
    def _point_to_line_dist(point: Point, line_start: Point, line_end: Point) -> float:
        """
        Perpendicular distance from a point to a line segment.
        Used to measure how straight a stroke is.
        """
        px, py = point
        x1, y1 = line_start
        x2, y2 = line_end

        line_len = math.dist(line_start, line_end)
        if line_len < 1e-6:
            return math.dist(point, line_start)

        # Cross product gives area of parallelogram → divide by base = height
        dist = abs((y2-y1)*px - (x2-x1)*py + x2*y1 - y2*x1) / line_len
        return dist

    @staticmethod
    def _snap_angle(angle_deg: float) -> float:
        """Snap angle to nearest 45° increment."""
        angles = [0, 45, 90, 135, 180, 225, 270, 315, 360]
        return min(angles, key=lambda a: abs(a - angle_deg % 360))

    @classmethod
    def _detect_arrow(cls, points: List[Point]) -> bool:
        """
        FIX 4: Detect if the stroke ends with a sharp direction change (arrowhead).

        Strategy:
          - Split the stroke into "body" (first 80%) and "tail" (last 20%).
          - Compute the body direction (start → split point).
          - Compute the tail direction (split point → end).
          - If the angle between body and tail > ARROW_ANGLE_THRESHOLD → arrow.
        """
        n = len(points)
        if n < 10:
            return False

        split_idx = max(1, int(n * (1.0 - cls.ARROW_TAIL_FRACTION)))

        body_start = points[0]
        body_end   = points[split_idx]
        tail_end   = points[-1]

        # Body direction vector
        bx = body_end[0] - body_start[0]
        by = body_end[1] - body_start[1]
        # Tail direction vector
        tx = tail_end[0] - body_end[0]
        ty = tail_end[1] - body_end[1]

        body_len = math.hypot(bx, by)
        tail_len = math.hypot(tx, ty)

        if body_len < 1e-6 or tail_len < 1e-6:
            return False

        # Angle between body and tail via dot product
        dot    = (bx * tx + by * ty) / (body_len * tail_len)
        dot    = max(-1.0, min(1.0, dot))   # clamp for numerical safety
        angle  = math.degrees(math.acos(dot))

        return angle > cls.ARROW_ANGLE_THRESHOLD

    @classmethod
    def analyze(cls, points: List[Point]) -> dict:
        """
        Analyze a completed stroke.
        Returns dict with:
          - is_straight:   bool (body is straight)
          - is_arrow:      bool (body straight + sharp tail turn)
          - snapped_points: [start, end] if straight else None
          - deviation_ratio: float (for paper metrics)
          - original_angle: float
          - snapped_angle: float

        ARROW-AWARE STRAIGHTNESS:
          Straightness is measured on the BODY only (first 80% of points).
          This way an arrow whose tail deliberately turns is not disqualified
          from "straight" detection just because the arrowhead deviates.
        """
        if len(points) < 5:
            return {'is_straight': False, 'is_arrow': False, 'snapped_points': None}

        n          = len(points)
        split_idx  = max(1, int(n * (1.0 - cls.ARROW_TAIL_FRACTION)))
        body_pts   = points[:split_idx]   # first 80%

        body_start = body_pts[0]
        body_end   = body_pts[-1]
        body_len   = math.dist(body_start, body_end)

        if body_len < 20:   # body too short to snap
            return {'is_straight': False, 'is_arrow': False, 'snapped_points': None}

        # Max deviation of body points from body_start→body_end line
        max_dev = max(
            cls._point_to_line_dist(p, body_start, body_end)
            for p in body_pts
        )
        deviation_ratio = max_dev / body_len

        # Original angle (body direction)
        dx = body_end[0] - body_start[0]
        dy = body_end[1] - body_start[1]
        original_angle = math.degrees(math.atan2(dy, dx)) % 360

        if deviation_ratio > cls.STRAIGHTNESS_THRESHOLD:
            return {
                'is_straight':     False,
                'is_arrow':        False,
                'snapped_points':  None,
                'deviation_ratio': deviation_ratio,
                'original_angle':  original_angle,
                'snapped_angle':   None,
            }

        # Snap angle
        snapped_angle = cls._snap_angle(original_angle)
        angle_rad     = math.radians(snapped_angle)

        # New endpoint keeping same body length, snapped direction
        new_end = (
            int(body_start[0] + body_len * math.cos(angle_rad)),
            int(body_start[1] + body_len * math.sin(angle_rad)),
        )

        # Arrow detection: body is straight, check tail for sharp direction change
        is_arrow = cls._detect_arrow(points)

        return {
            'is_straight':     True,
            'is_arrow':        is_arrow,
            'snapped_points':  [body_start, new_end],
            'deviation_ratio': deviation_ratio,
            'original_angle':  original_angle,
            'snapped_angle':   snapped_angle,
        }