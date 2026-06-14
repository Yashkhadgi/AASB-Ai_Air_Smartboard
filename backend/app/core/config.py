"""
backend/app/core/config.py
===========================
AASB — Central configuration for the backend server.

All tunable parameters live here so the rest of the codebase
imports `settings` and never hard-codes paths or ports.
"""

import os

# Project root = AASB/
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


class Settings:
    # ── Server ────────────────────────────────────────────────────────────
    HOST = "0.0.0.0"
    PORT = 8000

    # ── Canvas dimensions (must match engine) ─────────────────────────────
    CANVAS_W = 640
    CANVAS_H = 480

    # ── Engine subprocess ─────────────────────────────────────────────────
    ENGINE_SCRIPT = os.path.join(PROJECT_ROOT, "engine", "main.py")
    VENV_PYTHON   = os.path.join(PROJECT_ROOT, ".venv", "bin", "python")

    # ── Frontend static build (production) ────────────────────────────────
    FRONTEND_DIST = os.path.join(PROJECT_ROOT, "frontend", "dist")

    # ── Logging ───────────────────────────────────────────────────────────
    LOG_DIR = os.path.join(PROJECT_ROOT, "logs")


settings = Settings()
