import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
RESULTS_PATH = TESTS_DIR / "results.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


TEST_MODULES = [
    "test_gesture_classifier.py",
    "test_stroke_quality.py",
    "test_shape_recognition.py",
    "test_snap_engine.py",
    "test_websocket_latency.py",
]


def _load_module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _format_value(value):
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def _paper_table(results):
    rows = []
    for result in results:
        metrics = result["paper_metrics"]
        metric_text = "; ".join(f"{key}: {_format_value(value)}" for key, value in metrics.items())
        rows.append([result["test_name"], result["samples"], metric_text])

    headers = ["Experiment", "N", "Paper-ready metrics"]
    widths = [
        max(len(str(row[index])) for row in rows + [headers])
        for index in range(len(headers))
    ]
    line = "| " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))) + " |"
    sep = "| " + " | ".join("-" * widths[i] for i in range(len(headers))) + " |"
    body = [
        "| " + " | ".join(str(row[i]).ljust(widths[i]) for i in range(len(headers))) + " |"
        for row in rows
    ]
    return "\n".join([line, sep, *body])


def run_all():
    results = []
    assertion_count = 0
    for module_name in TEST_MODULES:
        module = _load_module(TESTS_DIR / module_name)
        results.append(module.run_experiment())
        for name in dir(module):
            if name.startswith("test_") and callable(getattr(module, name)):
                getattr(module, name)()
                assertion_count += 1

    output = {
        "suite": "AASB Testing Suite",
        "generated_by": "tests/run_all.py",
        "assertion_tests_passed": assertion_count,
        "results": results,
        "paper_table_markdown": _paper_table(results),
    }
    RESULTS_PATH.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def main():
    output = run_all()
    print("\nAASB Testing Suite - Paper-Ready Results")
    print(output["paper_table_markdown"])
    print(f"\nAssertion tests passed: {output['assertion_tests_passed']}")
    print(f"\nExported JSON: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
