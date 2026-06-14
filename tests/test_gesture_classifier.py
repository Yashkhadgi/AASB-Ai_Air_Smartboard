import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.gesture_engine.gesture_classifier import classify_gesture


SAMPLES_PER_CLASS = 50
GESTURES = ("draw", "erase", "idle")


def _finger(points, mcp, pip, tip, x, straight):
    points[mcp] = (x, 0.0)
    points[pip] = (x, -1.0)
    points[pip - 1] = (x, -0.5)
    if straight:
        points[tip] = (x, -2.0)
    else:
        points[tip] = (x + 0.75, -0.35)
    points[tip - 1] = (
        (points[pip][0] + points[tip][0]) / 2.0,
        (points[pip][1] + points[tip][1]) / 2.0,
    )


def synthetic_hand_landmarks(label, rng):
    points = [(0.0, 0.0) for _ in range(21)]
    pattern = {
        "draw": (True, False, False, False),
        "erase": (False, False, False, False),
        "idle": (True, True, False, False),
    }[label]

    for spec, straight in zip(
        ((5, 6, 8, -1.5), (9, 10, 12, -0.5), (13, 14, 16, 0.5), (17, 18, 20, 1.5)),
        pattern,
    ):
        _finger(points, *spec, straight=straight)

    return [
        (
            float(x + rng.normal(0.0, 0.01)),
            float(y + rng.normal(0.0, 0.01)),
        )
        for x, y in points
    ]


def _empty_confusion_matrix():
    return {truth: {pred: 0 for pred in GESTURES} for truth in GESTURES}


def run_experiment(samples_per_class=SAMPLES_PER_CLASS):
    rng = np.random.default_rng(20260609)
    confusion = _empty_confusion_matrix()
    predictions = []

    for truth in GESTURES:
        for _ in range(samples_per_class):
            predicted, confidence = classify_gesture(synthetic_hand_landmarks(truth, rng))
            confusion[truth][predicted] = confusion[truth].get(predicted, 0) + 1
            predictions.append(
                {
                    "truth": truth,
                    "predicted": predicted,
                    "confidence": float(confidence),
                }
            )

    total = len(predictions)
    correct = sum(item["truth"] == item["predicted"] for item in predictions)
    per_class_accuracy = {
        gesture: round(100.0 * confusion[gesture].get(gesture, 0) / samples_per_class, 2)
        for gesture in GESTURES
    }

    return {
        "test_name": "Gesture classifier",
        "samples": total,
        "samples_per_class": samples_per_class,
        "accuracy_pct": round(100.0 * correct / total, 2),
        "per_class_accuracy_pct": per_class_accuracy,
        "confusion_matrix": confusion,
        "prediction_counts": dict(Counter(item["predicted"] for item in predictions)),
        "paper_metrics": {
            "Accuracy (%)": round(100.0 * correct / total, 2),
            "Draw Acc. (%)": per_class_accuracy["draw"],
            "Erase Acc. (%)": per_class_accuracy["erase"],
            "Idle Acc. (%)": per_class_accuracy["idle"],
        },
    }


def test_synthetic_gesture_accuracy():
    results = run_experiment()
    assert results["samples"] == 150
    assert results["accuracy_pct"] >= 95.0
    for gesture in GESTURES:
        assert results["confusion_matrix"][gesture][gesture] >= math.ceil(SAMPLES_PER_CLASS * 0.95)


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
