"""
engine/stroke_engine/kalman_filter.py
======================================
AASB — Phase 2: Stroke Stabilization via 2D Kalman Filter
----------------------------------------------------------
PURPOSE:
    Removes high-frequency jitter from hand-tracking landmarks.
    The Kalman filter models the fingertip as a point moving with
    constant velocity and uses Bayesian state estimation to
    predict smooth positions from noisy sensor readings.

ALGORITHM — Discrete Linear Kalman Filter (2D):
    State vector:  x = [px, py, vx, vy]   (position + velocity)
    Observation:   z = [px, py]            (raw pixel coords only)

    Predict step:
        x̂_k|k-1 = F · x̂_k-1|k-1
        P_k|k-1  = F · P · Fᵀ + Q

    Update step:
        K = P_k|k-1 · Hᵀ · (H · P_k|k-1 · Hᵀ + R)⁻¹   (Kalman gain)
        x̂ = x̂_k|k-1 + K · (z - H · x̂_k|k-1)
        P  = (I - K·H) · P_k|k-1

    Matrices:
        F (transition):   [[1,0,dt,0],[0,1,0,dt],[0,0,1,0],[0,0,0,1]]
        H (observation):  [[1,0,0,0],[0,1,0,0]]
        Q (process noise): tuned for hand-speed range
        R (sensor noise):  tuned for MediaPipe landmark variance

TUNING NOTES (for paper §3.2):
    - Higher R  → filter trusts prediction more  → smoother but laggier
    - Higher Q  → filter trusts measurement more → less smooth but responsive
    - Values below are empirically tuned on 640×480 at 30 FPS.
      Q_pos=0.8 / Q_vel=2.0 / R=12.0 gave best RMSE on test strokes.

USAGE:
    kf = StrokeKalmanFilter()
    kf.reset()                          # call when new stroke begins
    smoothed = kf.update((px, py))      # call every frame
"""

import numpy as np


class StrokeKalmanFilter:
    """
    2D Kalman filter for fingertip position stabilization.

    Tracks position (px, py) and velocity (vx, vy) jointly,
    yielding smooth pixel coordinates for stroke rendering.
    """

    # ── Noise parameters (tunable for paper experiments) ──────────────────────
    # Note: These are default values; can be overridden per-hand via constructor
    PROCESS_NOISE_POS = 0.8    # Q: position process noise  (px²/frame)
    PROCESS_NOISE_VEL = 2.0    # Q: velocity process noise  (px²/frame)
    SENSOR_NOISE      = 12.0   # R: landmark measurement noise (px²)
    # ──────────────────────────────────────────────────────────────────────────

    def __init__(self, dt: float = 1.0, sensor_noise: float = 12.0, process_noise_pos: float = 0.8):
        """
        Args:
            dt: Time step between frames (normalised to 1.0 for 30 FPS).
            sensor_noise: Measurement noise (R). Higher = trust prediction more.
            process_noise_pos: Position process noise (Q_pos). Higher = trust measurement more.
        """
        self.dt = dt
        self.sensor_noise = sensor_noise
        self.process_noise_pos = process_noise_pos
        self._build_matrices()
        self.reset()

    def _build_matrices(self):
        """Construct constant system matrices (called once on init)."""
        dt = self.dt

        # ── State transition matrix F ──────────────────────────────────────
        # Models constant-velocity motion: pos += vel * dt
        self.F = np.array([
            [1, 0, dt,  0],
            [0, 1,  0, dt],
            [0, 0,  1,  0],
            [0, 0,  0,  1],
        ], dtype=np.float64)

        # ── Observation matrix H ───────────────────────────────────────────
        # We only observe position, not velocity
        self.H = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0],
        ], dtype=np.float64)

        # ── Process noise covariance Q ─────────────────────────────────────
        # Block-diagonal: separate noise for position and velocity
        q_p = self.process_noise_pos
        q_v = self.PROCESS_NOISE_VEL
        self.Q = np.diag([q_p, q_p, q_v, q_v])

        # ── Measurement noise covariance R ─────────────────────────────
        r = self.sensor_noise
        self.R = np.diag([r, r])

        # ── Convenience ───────────────────────────────────────────────────
        self.I = np.eye(4)

    def reset(self, initial_pos: tuple = (0.0, 0.0)):
        """
        Reset filter state. Call at the START of each new stroke
        to avoid carry-over velocity from the previous stroke.

        Args:
            initial_pos: (x, y) seed position in pixels.
        """
        px, py = float(initial_pos[0]), float(initial_pos[1])

        # State estimate: [px, py, vx=0, vy=0]
        self.x = np.array([px, py, 0.0, 0.0], dtype=np.float64)

        # Error covariance — start uncertain (large diagonal)
        self.P = np.eye(4) * 500.0

        self.initialized = False

    def update(self, measurement: tuple) -> tuple:
        """
        Process one raw fingertip measurement and return the filtered position.

        Args:
            measurement: (x, y) raw pixel coordinate from MediaPipe.

        Returns:
            (x, y) smoothed pixel coordinate as (int, int).
        """
        z = np.array([float(measurement[0]), float(measurement[1])], dtype=np.float64)

        # ── Seed state on first observation ───────────────────────────────
        if not self.initialized:
            self.x[0], self.x[1] = z[0], z[1]
            self.initialized = True
            return (int(round(z[0])), int(round(z[1])))

        # ── PREDICT ───────────────────────────────────────────────────────
        x_pred = self.F @ self.x                           # prior state
        P_pred = self.F @ self.P @ self.F.T + self.Q      # prior covariance

        # ── UPDATE ────────────────────────────────────────────────────────
        S = self.H @ P_pred @ self.H.T + self.R           # innovation covariance
        K = P_pred @ self.H.T @ np.linalg.inv(S)          # Kalman gain

        innovation = z - self.H @ x_pred                  # measurement residual
        self.x = x_pred + K @ innovation                  # posterior state
        self.P = (self.I - K @ self.H) @ P_pred           # posterior covariance

        # Return integer pixel position
        return (int(round(self.x[0])), int(round(self.x[1])))

    @property
    def position(self) -> tuple:
        """Current estimated position without consuming a measurement."""
        return (int(round(self.x[0])), int(round(self.x[1])))

    @property
    def velocity(self) -> tuple:
        """Current estimated velocity in px/frame (for adaptive brush size etc.)."""
        return (self.x[2], self.x[3])