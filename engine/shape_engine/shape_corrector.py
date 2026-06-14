# engine/shape_engine/shape_corrector.py

"""
engine/shape_engine/shape_corrector.py
========================================
AASB Phase 3 — Shape Corrector
--------------------------------
Takes recognized shape + original stroke points
and draws a perfect corrected shape onto the canvas.

  circle    → perfect circle (center + radius from bounding box)
  rectangle → perfect rectangle using approx corners if available,
              fallback to bounding box
  triangle  → isoceles triangle using bounding box anchor points
"""

import cv2
import numpy as np
from typing import List, Tuple, Optional

Point = Tuple[int, int]


class ShapeCorrector:

    @staticmethod
    def correct(canvas: np.ndarray, shape: str, bbox: tuple,
                color: tuple, thickness: int = 3,
                approx_points: Optional[List] = None) -> bool:
        """
        Draw corrected perfect shape onto canvas.

        Args:
            canvas:        Drawing canvas (modified in place)
            shape:         'circle' | 'rectangle' | 'triangle'
            bbox:          (x, y, w, h) bounding box of original stroke
            color:         BGR color tuple
            thickness:     Line thickness
            approx_points: Optional list of corner [x, y] pairs from approxPolyDP
                           Used for more accurate rectangle/triangle placement.

        Returns:
            True if correction was applied, False if shape unknown
        """
        x, y, w, h = bbox

        if shape == 'circle':
            # Center of bounding box, radius = avg of w/2 and h/2
            cx = x + w // 2
            cy = y + h // 2
            r  = (w + h) // 4
            cv2.circle(canvas, (cx, cy), r, color, thickness, cv2.LINE_AA)
            return True

        elif shape == 'rectangle':
            # FIX 8: Use approx corners when available for more accurate rectangle
            if approx_points and len(approx_points) == 4:
                pts = np.array(approx_points, dtype=np.int32).reshape((-1, 1, 2))
                cv2.polylines(canvas, [pts], True, color, thickness, cv2.LINE_AA)
            else:
                # Fallback: bounding box rectangle
                pt1 = (x, y)
                pt2 = (x + w, y + h)
                cv2.rectangle(canvas, pt1, pt2, color, thickness, cv2.LINE_AA)
            return True

        elif shape == 'triangle':
            # FIX 3: Draw isoceles-ish triangle from bounding box
            # Top-center, bottom-left, bottom-right
            cx = x + w // 2
            cy = y + h // 2
            pts = np.array([
                [cx,     y    ],   # top center
                [x,      y + h],   # bottom left
                [x + w,  y + h],   # bottom right
            ], np.int32)
            cv2.polylines(canvas, [pts], True, color, thickness, cv2.LINE_AA)
            return True

        return False