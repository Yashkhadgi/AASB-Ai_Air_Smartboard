import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.evaluation.metrics import StrokeQualityIndex
from engine.stroke_engine.kalman_filter import StrokeKalmanFilter


def _rmse(candidate, target):
    delta = np.asarray(candidate, dtype=float) - np.asarray(target, dtype=float)
    return float(np.sqrt(np.mean(np.sum(delta * delta, axis=1))))


def _synthetic_stroke(n=180, noise_sigma=5.0):
    rng = np.random.default_rng(20260609)
    t = np.linspace(0.0, 1.0, n)
    clean = np.column_stack((80.0 + 520.0 * t, 240.0 + 60.0 * np.sin(2.0 * np.pi * t)))
    jittery = clean + rng.normal(0.0, noise_sigma, clean.shape)
    return clean, jittery


def _apply_kalman(points):
    filt = StrokeKalmanFilter(dt=1.0)
    filt.reset(tuple(points[0]))
    return np.array([filt.update(tuple(point)) for point in points], dtype=float)


def run_experiment():
    clean, jittery = _synthetic_stroke()
    filtered = _apply_kalman(jittery)

    rmse_before = _rmse(jittery, clean)
    rmse_after = _rmse(filtered, clean)
    smoothness_before = StrokeQualityIndex.calculate([tuple(point) for point in jittery])
    smoothness_after = StrokeQualityIndex.calculate([tuple(point) for point in filtered])

    return {
        "test_name": "Stroke quality",
        "samples": int(len(clean)),
        "noise_model": "Gaussian, sigma=5 px",
        "rmse_before_px": round(rmse_before, 4),
        "rmse_after_px": round(rmse_after, 4),
        "rmse_reduction_pct": round(100.0 * (rmse_before - rmse_after) / rmse_before, 2),
        "smoothness_before": round(float(smoothness_before), 4),
        "smoothness_after": round(float(smoothness_after), 4),
        "smoothness_gain_pct": round(
            100.0 * (smoothness_after - smoothness_before) / max(smoothness_before, 1e-9),
            2,
        ),
        "paper_metrics": {
            "RMSE Before (px)": round(rmse_before, 4),
            "RMSE After (px)": round(rmse_after, 4),
            "RMSE Reduction (%)": round(100.0 * (rmse_before - rmse_after) / rmse_before, 2),
            "Smoothness Before": round(float(smoothness_before), 4),
            "Smoothness After": round(float(smoothness_after), 4),
        },
    }


def test_kalman_improves_jittery_stroke_quality():
    results = run_experiment()
    assert results["samples"] == 180
    assert results["rmse_after_px"] < results["rmse_before_px"]
    assert results["smoothness_after"] > results["smoothness_before"]
    assert math.isfinite(results["rmse_reduction_pct"])


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
