# engine/shape_engine/shape_recognizer.py

"""
engine/shape_engine/shape_recognizer.py
=========================================
AASB Phase 3 — Shape Recognizer
---------------------------------
Detects if a completed stroke forms a:
  - Circle / Ellipse
  - Rectangle / Square
  - Triangle
  - Line (handled by snap engine)

ALGORITHM:
  1. Convert stroke points to contour
  2. Compute shape features:
     - Aspect ratio
     - Extent (area / bounding box area)  
     - Solidity (area / convex hull area)
     - Circularity = 4π×area / perimeter²
  3. Match features to shape templates
  4. Use polygon approximation (approxPolyDP) for triangle/rectangle
"""

import cv2
import numpy as np
import math
from typing import List, Tuple, Optional

Point = Tuple[int, int]


class ShapeRecognizer:

    # Circle detection uses CONVEX HULL circularity (noise-robust).
    # Raw contour circularity degrades badly when hand-drawn noise creates
    # a jagged perimeter, inflating the denominator.  Hull smooths it out.
    # Threshold 0.82: perfect circle hull_circ ≈ 0.97+; noisy rect ≈ 0.81.
    CIRCLE_MIN_HULL_CIRCULARITY = 0.82

    # Rectangle thresholds (feature-based fallback)
    RECT_MIN_EXTENT      = 0.60
    RECT_MIN_SOLIDITY    = 0.80
    RECT_MAX_CIRCULARITY = 0.60   # raw circularity cap for fallback rect check

    # Triangle thresholds
    TRI_MIN_SOLIDITY = 0.75

    # Minimum area for any shape detection (2000 pixels)
    MIN_AREA_FOR_SHAPE = 2000

    # Minimum points required in stroke
    MIN_POINTS_FOR_SHAPE = 25

    # Aspect ratio guard for rectangle (not too thin/tall)
    RECT_MIN_ASPECT = 0.2
    RECT_MAX_ASPECT = 5.0

    @staticmethod
    def _get_features(points: List[Point]) -> dict:
        """Extract geometric features from stroke points."""
        if len(points) < 10:
            return {}

        contour = np.array(points, dtype=np.int32).reshape(-1, 1, 2)

        area      = cv2.contourArea(contour)
        perimeter = cv2.arcLength(contour, closed=True)

        if perimeter < 1e-6 or area < 100:
            return {}

        # Circularity: 1.0 = perfect circle
        circularity = (4 * math.pi * area) / (perimeter ** 2)

        # Bounding box
        x, y, w, h = cv2.boundingRect(contour)
        bbox_area   = w * h
        extent      = area / bbox_area if bbox_area > 0 else 0
        aspect      = w / h if h > 0 else 1

        # Convex hull solidity
        hull      = cv2.convexHull(contour)
        hull_area = cv2.contourArea(hull)
        solidity  = area / hull_area if hull_area > 0 else 0

        # Polygon approximation — used by triangle/rectangle logic
        epsilon = 0.04 * cv2.arcLength(contour, True)
        approx  = cv2.approxPolyDP(contour, epsilon, True)

        # Convex-hull circularity (noise-robust — used for circle detection)
        hull_perim    = cv2.arcLength(hull, True)
        hull_circ     = ((4 * math.pi * hull_area) / (hull_perim ** 2)
                         if hull_perim > 1e-6 else 0)

        return {
            'circularity':      circularity,
            'hull_circularity': hull_circ,
            'extent':           extent,
            'solidity':         solidity,
            'aspect':           aspect,
            'area':             area,
            'bbox':             (x, y, w, h),
            'perimeter':        perimeter,
            'contour':          contour,
            'hull':             hull,
            'approx':           approx,
            # approx_points for corrector to use actual corners
            'approx_points': approx.reshape(-1, 2).tolist() if approx is not None else None,
        }

    @classmethod
    def recognize(cls, points: List[Point]) -> dict:
        """
        Recognize shape from stroke points.
        Returns:
          - shape: 'circle' | 'rectangle' | 'triangle' | 'none'
          - features: dict of computed features
          - bbox: (x, y, w, h)
          - approx_points: list of corner points (if polygon detected)
        """
        # FIX 1: Minimum 25 points required
        if len(points) < cls.MIN_POINTS_FOR_SHAPE:
            return {'shape': 'none', 'features': {}, 'approx_points': None}

        feats = cls._get_features(points)
        if not feats:
            return {'shape': 'none', 'features': {}, 'approx_points': None}

        # FIX 1: Minimum area guard (2000 pixels)
        if feats['area'] < cls.MIN_AREA_FOR_SHAPE:
            return {'shape': 'none', 'features': feats, 'bbox': feats['bbox'], 'approx_points': None}

        circ      = feats['circularity']
        hull_circ = feats['hull_circularity']
        extent    = feats['extent']
        solidity  = feats['solidity']
        aspect    = feats['aspect']
        approx    = feats['approx']
        n_approx  = len(approx) if approx is not None else 0

        # ── Priority 1: Triangle (3 corners via approxPolyDP) ─────────────────
        # Check BEFORE circle so a triangular path isn't swallowed by hull_circ.
        if n_approx == 3 and solidity >= cls.TRI_MIN_SOLIDITY:
            return {
                'shape':         'triangle',
                'features':      feats,
                'bbox':          feats['bbox'],
                'approx_points': feats['approx_points'],
            }

        # ── Priority 2: Rectangle — approxPolyDP 4 corners ───────────────────
        # Check BEFORE circle so a rectangular path isn't mis-fired as circle
        # when hull_circularity is accidentally high for a near-square bbox.
        if n_approx == 4 and solidity >= cls.RECT_MIN_SOLIDITY:
            if cls.RECT_MIN_ASPECT < aspect < cls.RECT_MAX_ASPECT:
                return {
                    'shape':         'rectangle',
                    'features':      feats,
                    'bbox':          feats['bbox'],
                    'approx_points': feats['approx_points'],
                }

        # ── Priority 3: Circle — convex-hull circularity (noise-robust) ───────
        # hull_circularity is stable even when noisy hand-drawn strokes create
        # a jagged raw perimeter (which would kill raw circularity).
        # Threshold 0.82: hand-drawn circles score ~0.90-0.97; rectangles ~0.78-0.81.
        if hull_circ >= cls.CIRCLE_MIN_HULL_CIRCULARITY:
            return {
                'shape':         'circle',
                'features':      feats,
                'bbox':          feats['bbox'],
                'approx_points': feats['approx_points'],
            }

        # ── Rectangle fallback (feature-based, no clean approx polygon) ───────
        # Catches sloppy rectangles whose approx gives 5+ corners.
        if (solidity >= cls.RECT_MIN_SOLIDITY and
                extent >= cls.RECT_MIN_EXTENT and
                circ < cls.RECT_MAX_CIRCULARITY and
                cls.RECT_MIN_ASPECT < aspect < cls.RECT_MAX_ASPECT):
            return {
                'shape':         'rectangle',
                'features':      feats,
                'bbox':          feats['bbox'],
                'approx_points': feats['approx_points'],
            }

        return {'shape': 'none', 'features': feats, 'bbox': feats.get('bbox'), 'approx_points': None}