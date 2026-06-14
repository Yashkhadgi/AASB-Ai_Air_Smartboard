import asyncio
import contextlib
import io
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.websocket import WebSocketManager


ROUNDS = 100


class MockWebSocket:
    def __init__(self, name):
        self.name = name
        self.accepted = False
        self.sent = []

    async def accept(self):
        self.accepted = True

    async def send_json(self, message):
        await asyncio.sleep(0)
        self.sent.append(message)


async def _measure_round_trip(rounds=ROUNDS):
    manager = WebSocketManager()
    engine = MockWebSocket("engine")
    browser = MockWebSocket("browser")
    await manager.connect_engine(engine)
    await manager.connect_browser(browser)

    latencies_ms = []
    for index in range(rounds):
        payload = {
            "type": "stroke",
            "message_id": index,
            "points": [(index, index + 1), (index + 2, index + 3)],
        }
        started = time.perf_counter()
        await manager.broadcast_to_browsers(payload)
        await manager.send_to_engine({"type": "ack", "message_id": index})
        latencies_ms.append((time.perf_counter() - started) * 1000.0)

        assert browser.sent[-1]["message_id"] == index
        assert engine.sent[-1]["message_id"] == index

    return latencies_ms


def run_experiment(rounds=ROUNDS):
    with contextlib.redirect_stdout(io.StringIO()):
        latencies_ms = asyncio.run(_measure_round_trip(rounds))
    avg_latency = statistics.fmean(latencies_ms)
    max_latency = max(latencies_ms)
    p95_latency = sorted(latencies_ms)[int(0.95 * (len(latencies_ms) - 1))]
    return {
        "test_name": "WebSocket latency",
        "samples": rounds,
        "avg_latency_ms": round(avg_latency, 4),
        "max_latency_ms": round(max_latency, 4),
        "p95_latency_ms": round(p95_latency, 4),
        "paper_metrics": {
            "Avg Latency (ms)": round(avg_latency, 4),
            "P95 Latency (ms)": round(p95_latency, 4),
            "Max Latency (ms)": round(max_latency, 4),
        },
    }


def test_mock_websocket_round_trip_latency():
    results = run_experiment()
    assert results["samples"] == ROUNDS
    assert results["avg_latency_ms"] >= 0.0
    assert results["max_latency_ms"] >= results["avg_latency_ms"]
    assert results["max_latency_ms"] < 50.0


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
