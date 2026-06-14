import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.stroke_engine.snap_engine import SnapEngine


TARGET_ANGLES = (0, 45, 90, 135, 180)
SAMPLES_PER_ANGLE = 20


def _angle_delta(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def synthetic_noisy_line(angle_deg, rng, n=40, length=240.0):
    start = np.array([100.0, 100.0])
    theta = math.radians(angle_deg)
    direction = np.array([math.cos(theta), math.sin(theta)])
    normal = np.array([-math.sin(theta), math.cos(theta)])
    points = []
    for u in np.linspace(0.0, 1.0, n):
        clean = start + direction * length * u
        noisy = clean + normal * rng.normal(0.0, 2.0) + rng.normal(0.0, 0.5, 2)
        points.append(tuple(np.round(noisy).astype(int)))
    return points


def run_experiment(samples_per_angle=SAMPLES_PER_ANGLE):
    rows = []
    before_errors = []
    after_errors = []
    snapped_count = 0

    for angle in TARGET_ANGLES:
        angle_before = []
        angle_after = []
        angle_snapped = 0
        for index in range(samples_per_angle):
            rng = np.random.default_rng(20260609 + int(angle) * 100 + index)
            result = SnapEngine.analyze(synthetic_noisy_line(angle, rng))
            before_error = _angle_delta(result["original_angle"], angle)
            before_errors.append(before_error)
            angle_before.append(before_error)

            if result["is_straight"]:
                snapped_count += 1
                angle_snapped += 1
                after_error = _angle_delta(result["snapped_angle"], angle)
            else:
                after_error = before_error
            after_errors.append(after_error)
            angle_after.append(after_error)

        rows.append(
            {
                "target_angle_deg": angle,
                "snap_accuracy_pct": round(100.0 * angle_snapped / samples_per_angle, 2),
                "angle_error_before_deg": round(float(np.mean(angle_before)), 4),
                "angle_error_after_deg": round(float(np.mean(angle_after)), 4),
            }
        )

    before_mean = float(np.mean(before_errors))
    after_mean = float(np.mean(after_errors))
    total = samples_per_angle * len(TARGET_ANGLES)
    return {
        "test_name": "Snap engine",
        "samples": total,
        "samples_per_angle": samples_per_angle,
        "snap_accuracy_pct": round(100.0 * snapped_count / total, 2),
        "angle_error_before_deg": round(before_mean, 4),
        "angle_error_after_deg": round(after_mean, 4),
        "angle_error_reduction_pct": round(100.0 * (before_mean - after_mean) / before_mean, 2),
        "per_angle": rows,
        "paper_metrics": {
            "Snap Accuracy (%)": round(100.0 * snapped_count / total, 2),
            "Angle Error Before (deg)": round(before_mean, 4),
            "Angle Error After (deg)": round(after_mean, 4),
            "Angle Error Reduction (%)": round(100.0 * (before_mean - after_mean) / before_mean, 2),
        },
    }


def test_snap_engine_reduces_angle_error():
    results = run_experiment()
    assert results["samples"] == 100
    assert results["snap_accuracy_pct"] >= 95.0
    assert results["angle_error_after_deg"] <= results["angle_error_before_deg"]


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
