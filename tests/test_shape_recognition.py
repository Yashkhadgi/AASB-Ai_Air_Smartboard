import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.shape_engine.shape_recognizer import ShapeRecognizer


SHAPES = ("circle", "rectangle")
SAMPLES_PER_CLASS = 50


def synthetic_circle(rng, center=(320, 240), radius=90, n=96):
    points = []
    for angle in np.linspace(0.0, 2.0 * np.pi, n, endpoint=False):
        clean = np.array(center) + radius * np.array([np.cos(angle), np.sin(angle)])
        noisy = clean + rng.normal(0.0, 1.5, 2)
        points.append(tuple(np.round(noisy).astype(int)))
    return points


def synthetic_rectangle(rng, origin=(200, 150), size=(220, 130), edge_samples=25):
    x, y = origin
    w, h = size
    points = []
    for u in np.linspace(0.0, 1.0, edge_samples, endpoint=False):
        points.append((x + int(w * u), y))
    for u in np.linspace(0.0, 1.0, edge_samples, endpoint=False):
        points.append((x + w, y + int(h * u)))
    for u in np.linspace(0.0, 1.0, edge_samples, endpoint=False):
        points.append((x + w - int(w * u), y + h))
    for u in np.linspace(0.0, 1.0, edge_samples, endpoint=False):
        points.append((x, y + h - int(h * u)))

    return [
        tuple((np.array(point) + rng.normal(0.0, 1.2, 2)).round().astype(int))
        for point in points
    ]


def _precision_recall_f1(confusion, label):
    tp = confusion[label].get(label, 0)
    fp = sum(confusion[truth].get(label, 0) for truth in SHAPES if truth != label)
    fn = sum(confusion[label].get(pred, 0) for pred in SHAPES if pred != label)
    fn += confusion[label].get("none", 0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def run_experiment(samples_per_class=SAMPLES_PER_CLASS):
    generators = {
        "circle": synthetic_circle,
        "rectangle": synthetic_rectangle,
    }
    confusion = {truth: defaultdict(int) for truth in SHAPES}

    for truth in SHAPES:
        for index in range(samples_per_class):
            rng = np.random.default_rng(20260609 + index + 1000 * SHAPES.index(truth))
            prediction = ShapeRecognizer.recognize(generators[truth](rng))["shape"]
            confusion[truth][prediction] += 1

    confusion = {truth: dict(preds) for truth, preds in confusion.items()}
    labels = {label: _precision_recall_f1(confusion, label) for label in SHAPES}
    macro_precision = float(np.mean([values[0] for values in labels.values()]))
    macro_recall = float(np.mean([values[1] for values in labels.values()]))
    macro_f1 = float(np.mean([values[2] for values in labels.values()]))
    correct = sum(confusion[label].get(label, 0) for label in SHAPES)
    total = samples_per_class * len(SHAPES)

    return {
        "test_name": "Shape recognition",
        "samples": total,
        "samples_per_class": samples_per_class,
        "accuracy_pct": round(100.0 * correct / total, 2),
        "precision": round(macro_precision, 4),
        "recall": round(macro_recall, 4),
        "f1": round(macro_f1, 4),
        "per_class": {
            label: {
                "precision": round(values[0], 4),
                "recall": round(values[1], 4),
                "f1": round(values[2], 4),
            }
            for label, values in labels.items()
        },
        "confusion_matrix": confusion,
        "paper_metrics": {
            "Accuracy (%)": round(100.0 * correct / total, 2),
            "Precision": round(macro_precision, 4),
            "Recall": round(macro_recall, 4),
            "F1": round(macro_f1, 4),
        },
    }


def test_shape_recognizer_accuracy():
    results = run_experiment()
    assert results["samples"] == 100
    assert results["accuracy_pct"] >= 95.0
    assert results["precision"] >= 0.95
    assert results["recall"] >= 0.95
    assert results["f1"] >= 0.95


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
