#!/bin/bash
# ══════════════════════════════════════════════════════════════════════════════
# AASB — AI Air Smartboard
# Start Script — Builds frontend and launches the production server
# ══════════════════════════════════════════════════════════════════════════════

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "═══════════════════════════════════════"
echo "  AASB — AI Air Smartboard"
echo "═══════════════════════════════════════"
echo ""

# Activate virtual environment
if [ -d ".venv" ]; then
    echo "[1/3] Activating virtual environment..."
    source .venv/bin/activate
else
    echo "[ERROR] .venv not found. Run: python -m venv .venv && pip install -r backend/requirements.txt"
    exit 1
fi

# Build frontend
if [ -d "frontend" ]; then
    echo "[2/3] Building frontend..."
    cd frontend && npm run build && cd ..
    echo "  ✅ Frontend built → frontend/dist/"
else
    echo "[WARN] frontend/ not found. Skipping build."
fi

# Start backend (serves frontend + WebSocket + engine)
echo "[3/3] Starting backend on port 8000..."
echo "  Open: http://localhost:8000"
echo ""
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
