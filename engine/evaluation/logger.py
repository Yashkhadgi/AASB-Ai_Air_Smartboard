import os
import csv
import json
from datetime import datetime

class EvaluationLogger:
    def __init__(self, log_dir="logs"):
        # Put logs in the root AASB/logs folder
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.log_dir = os.path.join(project_root, log_dir)
        os.makedirs(self.log_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.csv_path = os.path.join(self.log_dir, f"evaluation_{timestamp}.csv")
        self.summary_path = os.path.join(self.log_dir, f"summary_{timestamp}.json")
        
        self.frame_data = []
        self.stroke_sqi = []

    def log_frame(self, fps, latency, gesture_accuracy):
        """Logs metrics per frame."""
        self.frame_data.append({
            "timestamp": datetime.now().isoformat(),
            "fps": fps,
            "latency_ms": latency,
            "gesture_accuracy_pct": gesture_accuracy
        })

    def log_stroke(self, sqi):
        """Logs Stroke Quality Index when a stroke finishes."""
        self.stroke_sqi.append(sqi)

    def save(self):
        """Writes collected logs to disk."""
        if not self.frame_data:
            print("[EvaluationLogger] No data to save.")
            return

        # Save CSV for frame data
        with open(self.csv_path, mode='w', newline='') as f:
            fieldnames = ["timestamp", "fps", "latency_ms", "gesture_accuracy_pct"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(self.frame_data)

        # Calculate and save summary JSON
        avg_fps = sum(d["fps"] for d in self.frame_data) / len(self.frame_data)
        avg_latency = sum(d["latency_ms"] for d in self.frame_data) / len(self.frame_data)
        final_accuracy = self.frame_data[-1]["gesture_accuracy_pct"] if self.frame_data else 0.0
        
        avg_sqi = sum(self.stroke_sqi) / len(self.stroke_sqi) if self.stroke_sqi else 0.0

        summary = {
            "total_frames": len(self.frame_data),
            "average_fps": avg_fps,
            "average_latency_ms": avg_latency,
            "final_gesture_accuracy_pct": final_accuracy,
            "total_strokes": len(self.stroke_sqi),
            "average_sqi": avg_sqi
        }

        with open(self.summary_path, "w") as f:
            json.dump(summary, f, indent=4)

        print(f"[EvaluationLogger] Saved detailed logs to {self.csv_path}")
        print(f"[EvaluationLogger] Saved summary to {self.summary_path}")
