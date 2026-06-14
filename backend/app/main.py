"""
backend/app/main.py
====================
AASB — FastAPI Application Entry Point

Responsibilities:
    1. Serve the REST API (health, engine control, canvas state)
    2. Host WebSocket endpoints for engine and browser clients
    3. Manage the engine subprocess lifecycle (auto-start on boot)
    4. Serve the frontend static build in production mode
"""

import os
import sys
import signal
import subprocess
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.app.core.config import settings, PROJECT_ROOT
from backend.app.core.websocket import manager


# ── Engine Subprocess Manager ─────────────────────────────────────────────────

class EngineProcess:
    """
    Manages the hand-tracking engine as a child process.
    The engine runs in headless mode and connects back to this
    server via WebSocket at /ws/engine.
    """

    def __init__(self):
        self.process: subprocess.Popen | None = None

    def start(self) -> bool:
        """Launch the engine subprocess in headless mode."""
        if self.is_running:
            return True  # already running

        try:
            cmd = [
                settings.VENV_PYTHON,
                settings.ENGINE_SCRIPT,
                "--headless",
            ]
            # Ensure logs directory exists and redirect output to engine.log
            os.makedirs(settings.LOG_DIR, exist_ok=True)
            log_file = open(os.path.join(settings.LOG_DIR, "engine.log"), "a", encoding="utf-8")
            
            self.process = subprocess.Popen(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                # Engine runs from the AASB root so imports work
                cwd=PROJECT_ROOT,
            )
            print(f"[Backend] Engine started (PID {self.process.pid}), logging to engine.log")
            return True

        except Exception as e:
            print(f"[Backend] Failed to start engine: {e}")
            self.process = None
            return False

    def stop(self):
        """Gracefully terminate the engine subprocess."""
        if self.process and self.process.poll() is None:
            pid = self.process.pid
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            print(f"[Backend] Engine stopped (PID {pid})")
        self.process = None

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None


engine_proc = EngineProcess()


# ── App Lifecycle ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start engine on boot, stop on shutdown."""
    print("[Backend] Starting AASB backend...")
    # Auto-start engine (non-blocking — engine connects via WebSocket)
    engine_proc.start()
    yield
    # Cleanup
    engine_proc.stop()
    print("[Backend] Backend shutdown complete.")


# ── FastAPI App ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="AASB — AI Air Smartboard",
    description="Real-time gesture-driven virtual smartboard backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # permissive for dev; lock down in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST API ──────────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    """Basic health probe."""
    return {"status": "ok"}


@app.get("/api/status")
def get_status():
    """Returns overall system status."""
    return {
        "engine_running": engine_proc.is_running,
        "engine_ws_connected": manager.engine_connected,
        "browser_count": manager.browser_count,
    }


@app.post("/api/engine/start")
def start_engine():
    """Manually start the engine subprocess."""
    ok = engine_proc.start()
    return {"started": ok, "running": engine_proc.is_running}


@app.post("/api/engine/stop")
def stop_engine():
    """Manually stop the engine subprocess."""
    engine_proc.stop()
    return {"stopped": True, "running": engine_proc.is_running}


# ── WebSocket Endpoints ──────────────────────────────────────────────────────

@app.websocket("/ws/engine")
async def ws_engine(websocket: WebSocket):
    """
    WebSocket endpoint for the engine client.
    Engine sends hand-tracking events here; they are broadcast to browsers.
    """
    await manager.connect_engine(websocket)
    # Notify browsers that engine is online
    await manager.broadcast_to_browsers({
        "type": "engine_status",
        "running": True,
    })
    try:
        while True:
            data = await websocket.receive_json()
            # Forward all engine events to browser clients
            await manager.broadcast_to_browsers(data)
    except WebSocketDisconnect:
        await manager.disconnect_engine()


@app.websocket("/ws/browser")
async def ws_browser(websocket: WebSocket):
    """
    WebSocket endpoint for browser clients.
    Browser receives engine events; can send commands back to engine.
    """
    await manager.connect_browser(websocket)
    # Send current engine status on connect
    await websocket.send_json({
        "type": "engine_status",
        "running": manager.engine_connected,
    })
    try:
        while True:
            data = await websocket.receive_json()
            # Forward browser commands to engine
            await manager.send_to_engine(data)
            # Also broadcast to other browsers (e.g., clear)
            await manager.broadcast_to_browsers(data)
    except WebSocketDisconnect:
        await manager.disconnect_browser(websocket)


# ── Legacy /ws endpoint (backward compat) ────────────────────────────────────

@app.websocket("/ws")
async def ws_legacy(websocket: WebSocket):
    """Backward-compatible endpoint — treated as browser client."""
    await ws_browser(websocket)


# ── Serve Frontend Static Files (Production) ─────────────────────────────────

if os.path.isdir(settings.FRONTEND_DIST):
    # Serve static assets (JS, CSS, images)
    app.mount("/assets", StaticFiles(
        directory=os.path.join(settings.FRONTEND_DIST, "assets")
    ), name="assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """SPA fallback — serve index.html for all non-API routes."""
        file_path = os.path.join(settings.FRONTEND_DIST, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(settings.FRONTEND_DIST, "index.html"))
