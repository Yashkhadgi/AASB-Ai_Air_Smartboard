import time
import math
import numpy as np

class FPSCounter:
    def __init__(self, alpha=0.1):
        self.fps = 0.0
        self.prev_time = time.time()
        self.alpha = alpha

    def update(self):
        now = time.time()
        dt = max(now - self.prev_time, 1e-6)
        current_fps = 1.0 / dt
        if self.fps == 0.0:
            self.fps = current_fps
        else:
            self.fps = self.alpha * current_fps + (1.0 - self.alpha) * self.fps
        self.prev_time = now
        return self.fps

    def get(self):
        return self.fps


class LatencyTracker:
    def __init__(self):
        self.start_time = None

    def start(self):
        self.start_time = time.perf_counter()

    def end(self):
        if self.start_time is None:
            return 0.0
        end_time = time.perf_counter()
        latency_ms = (end_time - self.start_time) * 1000.0
        self.start_time = None
        return latency_ms


class GestureAccuracy:
    """
    Since this is a real-time system, we measure accuracy as gesture stability.
    If a gesture is held without jittering (the raw prediction matches the 
    smoothed prediction), we count it as accurate.
    """
    def __init__(self):
        self.total_frames = 0
        self.stable_frames = 0

    def update(self, raw_gesture, smoothed_gesture):
        self.total_frames += 1
        if raw_gesture == smoothed_gesture:
            self.stable_frames += 1

    def get_accuracy(self):
        if self.total_frames == 0:
            return 0.0
        return (self.stable_frames / self.total_frames) * 100.0


class StrokeQualityIndex:
    """
    Calculates the Stroke Quality Index (SQI).
    Here we calculate the ratio of the straight-line distance (chord length) 
    to the actual path length (arc length) to measure trajectory efficiency,
    combined with angular deviation. 
    A smoother stroke will have higher SQI (closer to 1.0).
    """
    @staticmethod
    def calculate(points):
        if not points or len(points) < 3:
            return 1.0 # Perfect if not enough points to be jittery

        pts = np.array(points, dtype=np.float32)
        
        # 1. Path Efficiency (Chord Length / Arc Length)
        chord_length = np.linalg.norm(pts[-1] - pts[0])
        diffs = np.diff(pts, axis=0)
        arc_length = np.sum(np.linalg.norm(diffs, axis=1))
        
        efficiency = chord_length / arc_length if arc_length > 0 else 1.0

        # 2. Angular Jitter
        # Calculate angles between consecutive segments
        vectors = diffs / (np.linalg.norm(diffs, axis=1, keepdims=True) + 1e-6)
        dot_products = np.sum(vectors[:-1] * vectors[1:], axis=1)
        # Clip for numerical stability
        dot_products = np.clip(dot_products, -1.0, 1.0)
        angles = np.arccos(dot_products)
        
        # Average angular deviation per segment
        avg_angle_jitter = np.mean(angles)
        
        # Map jitter to a 0-1 scale where 0 jitter is 1.0 score.
        # Max reasonable average jitter could be pi/2.
        jitter_score = max(0.0, 1.0 - (avg_angle_jitter / (math.pi / 2)))

        # Combined SQI (Range roughly 0.0 to 1.0)
        sqi = (efficiency * 0.5) + (jitter_score * 0.5)
        return float(sqi)
