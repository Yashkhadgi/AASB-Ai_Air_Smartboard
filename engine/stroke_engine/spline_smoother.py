"""
engine/stroke_engine/spline_smoother.py
========================================
AASB — Phase 2: Stroke Refinement via B-Spline Interpolation
-------------------------------------------------------------
PURPOSE:
    After Kalman filtering (which handles per-frame jitter), this module
    applies a second-pass B-spline fit to completed stroke segments.
    The result is a visually smooth curve that preserves the overall
    shape of the gesture while eliminating residual micro-tremor.

ALGORITHM — Parametric B-Spline Smoothing:
    1. Collect N raw (Kalman-filtered) points for a stroke segment.
    2. Fit a B-spline curve using scipy.interpolate.splprep.
       - s (smoothing factor) controls how tightly the spline
         follows the data vs. how smooth the output is.
       - k=3 gives cubic splines (C² continuity — curvature smooth).
    3. Evaluate the spline at M evenly-spaced parameter values
       (M > N for upsampling) to get a dense, smooth polyline.
    4. Return the upsampled polyline for rendering via cv2.polylines.

WHEN TO APPLY:
    - Real-time mode:  buffer ~8-15 points, emit spline every update
                       for a "live smoothing" effect (see SplineBuffer).
    - Post-stroke mode: apply once when the user lifts their finger
                        to produce a clean finalised stroke.

PARAMETRIC FORMULATION (for paper §3.3):
    Given control points {(x_i, y_i)}, parameterised by arc-length t ∈ [0,1],
    the spline S(t) = (X(t), Y(t)) is computed such that:
        Σ_i [(X(t_i) - x_i)² + (Y(t_i) - y_i)²] + s·∫|S''(t)|² dt  →  min

    This is a regularised least-squares problem where s trades fit
    fidelity against second-derivative (curvature) magnitude.

TUNING (for paper §3.3):
    s=0.0  → interpolating spline (passes through all points, noisy)
    s=0.5  → mild smoothing
    s=2.0  → strong smoothing (default — good visual result)
    k=3    → cubic spline (standard for strokes)

USAGE:
    # One-shot (post-stroke)
    pts = [(x0,y0), (x1,y1), ...]
    smooth_pts = SplineSmoother.smooth(pts, s=2.0, upsample=4)
    cv2.polylines(canvas, [np.array(smooth_pts)], False, color, thickness)

    # Streaming (real-time buffer)
    buf = SplineBuffer(window=12, s=1.5)
    buf.push((x, y))
    smooth_pts = buf.get_smooth()   # call each frame
"""

import numpy as np
from typing import List, Tuple, Optional

# scipy is used only for spline fitting — lightweight dependency
try:
    from scipy.interpolate import splprep, splev
    _SCIPY_AVAILABLE = True
except ImportError:
    _SCIPY_AVAILABLE = False
    print("[AASB] WARNING: scipy not found. Spline smoother will fall back to "
          "moving-average. Run: pip install scipy")


Point = Tuple[int, int]


class SplineSmoother:
    """
    Static utility class for B-spline smoothing of stroke point lists.
    """

    @staticmethod
    def smooth(
        points: List[Point],
        s: float = 2.0,
        k: int = 3,
        upsample: int = 4,
    ) -> List[Point]:
        """
        Fit a B-spline to a list of points and return a denser smooth polyline.

        Args:
            points:   List of (x, y) int pixel coordinates.
            s:        Smoothing factor (higher = smoother, less faithful).
            k:        Spline degree (3 = cubic, recommended).
            upsample: Output density multiplier relative to input length.
                      upsample=4 → 4x more output points than input points.

        Returns:
            List of (x, y) int pixel coordinates on the smooth curve.
            Returns the original list unchanged if too few points or scipy missing.
        """
        if len(points) < (k + 1):
            # Need at least k+1 points to fit a degree-k spline
            return points

        if not _SCIPY_AVAILABLE:
            return SplineSmoother._moving_average_fallback(points, window=5)

        # Convert to numpy arrays (float for precision)
        pts = np.array(points, dtype=np.float64)
        x, y = pts[:, 0], pts[:, 1]

        # Remove duplicate consecutive points (splprep requirement)
        mask = np.ones(len(x), dtype=bool)
        for i in range(1, len(x)):
            if x[i] == x[i-1] and y[i] == y[i-1]:
                mask[i] = False
        x, y = x[mask], y[mask]

        if len(x) < (k + 1):
            return points

        try:
            # Fit parametric spline; tck = (knots, coefficients, degree)
            tck, _ = splprep([x, y], s=s, k=k, quiet=True)

            # Evaluate at upsampled parameter values t ∈ [0, 1]
            n_out = max(len(points) * upsample, len(points))
            t_eval = np.linspace(0.0, 1.0, n_out)
            x_smooth, y_smooth = splev(t_eval, tck)

            return [(int(round(xi)), int(round(yi)))
                    for xi, yi in zip(x_smooth, y_smooth)]

        except Exception as e:
            # Graceful fallback — never crash the drawing loop
            print(f"[SplineSmoother] splprep failed ({e}), using raw points.")
            return points

    @staticmethod
    def _moving_average_fallback(points: List[Point], window: int = 5) -> List[Point]:
        """
        Simple moving-average smoothing used when scipy is unavailable.
        Less mathematically elegant but functional.
        """
        if len(points) <= window:
            return points
        pts = np.array(points, dtype=np.float64)
        kernel = np.ones(window) / window
        xs = np.convolve(pts[:, 0], kernel, mode='same')
        ys = np.convolve(pts[:, 1], kernel, mode='same')
        return [(int(round(xi)), int(round(yi))) for xi, yi in zip(xs, ys)]


class SplineBuffer:
    """
    Sliding-window spline smoother for real-time stroke rendering.

    Maintains a FIFO buffer of the most recent N Kalman-filtered points
    and re-fits the spline every frame, producing smooth "live" strokes.

    Architecture:
        MediaPipe → KalmanFilter → SplineBuffer → canvas polyline

    The buffer uses a sliding window rather than the full stroke history
    to keep splprep O(window) instead of O(stroke_length) each frame.
    """

    def __init__(self, window: int = 12, s: float = 1.5, k: int = 3):
        """
        Args:
            window: Number of most-recent points to fit spline through.
                    12–16 works well at 30 FPS for 640×480 canvas.
            s:      Smoothing factor (see SplineSmoother.smooth).
            k:      Spline degree (3 = cubic).
        """
        self.window = window
        self.s = s
        self.k = k
        self._buf: List[Point] = []

    def push(self, point: Point):
        """Add a new (Kalman-filtered) point to the buffer."""
        self._buf.append(point)
        if len(self._buf) > self.window:
            self._buf.pop(0)

    def get_smooth(self) -> List[Point]:
        """
        Return smooth polyline for the current window contents.
        Safe to call every frame.
        """
        if len(self._buf) < 2:
            return list(self._buf)
        return SplineSmoother.smooth(self._buf, s=self.s, k=self.k, upsample=3)

    def clear(self):
        """Clear buffer — call when a new stroke begins."""
        self._buf.clear()

    @property
    def size(self) -> int:
        return len(self._buf)