"""
backend/app/core/websocket.py
==============================
AASB — WebSocket Connection Manager (Multi-Client)

Architecture:
    Engine  ──ws──▶  Backend  ──ws──▶  Browser(s)
                     (this hub)

Client types:
    "engine"  — the Python hand-tracking engine (exactly 0 or 1)
    "browser" — any number of browser tabs viewing the smartboard

Routing rules:
    Engine messages  → broadcast to ALL browser clients
    Browser messages → forward to the engine client (if connected)

This prevents echo loops and keeps the data flow unidirectional
for the primary path (engine → browser).
"""

from fastapi import WebSocket
from typing import Dict, List, Optional
import asyncio
import json


class WebSocketManager:
    """
    Manages WebSocket connections for the AASB real-time pipeline.

    Separates engine and browser connections to enable directional
    message routing without echo.
    """

    def __init__(self):
        # The single engine connection (if any)
        self.engine: Optional[WebSocket] = None
        # All browser viewer connections
        self.browsers: List[WebSocket] = []
        # Lock for thread-safe connection management
        self._lock = asyncio.Lock()
        # Priority queue variables
        self.camera_queue = asyncio.Queue()
        self.last_stroke_time = 0.0
        self._camera_task = None

    async def connect_engine(self, websocket: WebSocket):
        """Register the engine as the data source."""
        await websocket.accept()
        async with self._lock:
            self.engine = websocket
        print("[WebSocket] Engine connected.")

    async def connect_browser(self, websocket: WebSocket):
        """Register a browser as a data viewer."""
        await websocket.accept()
        async with self._lock:
            self.browsers.append(websocket)
        count = len(self.browsers)
        print(f"[WebSocket] Browser connected. Total browsers: {count}")

    async def disconnect_engine(self):
        """Handle engine disconnection."""
        async with self._lock:
            self.engine = None
        print("[WebSocket] Engine disconnected.")
        # Notify all browsers that engine went offline
        await self.broadcast_to_browsers({
            "type": "engine_status",
            "running": False,
        })

    async def disconnect_browser(self, websocket: WebSocket):
        """Handle browser disconnection."""
        async with self._lock:
            if websocket in self.browsers:
                self.browsers.remove(websocket)
        count = len(self.browsers)
        print(f"[WebSocket] Browser disconnected. Total browsers: {count}")

    async def broadcast_to_browsers(self, message: dict):
        """
        Send a message to ALL connected browser clients.
        Priority queueing:
        - Stroke events: sent immediately (low latency is critical)
        - Camera frames: sent only if no stroke in last 50ms (video can lag)
        """
        msg_type = message.get("type")
        
        # STROKE PRIORITY: send immediately, bypassing all queues
        if msg_type in ("stroke", "strokes", "erase", "end_stroke"):
            self.last_stroke_time = asyncio.get_event_loop().time()
            await self._direct_broadcast(message)
            return
        
        # Camera frames: buffer and drop aggressively if strokes are recent
        if msg_type == "camera_frame":
            # Lazy-start the camera frame sender task
            if self._camera_task is None or self._camera_task.done():
                self._camera_task = asyncio.create_task(self._process_camera_queue())
            
            # Keep only the latest frame to prevent queue buildup and lag
            while not self.camera_queue.empty():
                try:
                    self.camera_queue.get_nowait()
                    self.camera_queue.task_done()
                except asyncio.QueueEmpty:
                    break
            self.camera_queue.put_nowait(message)
            return
        
        # Other events: send immediately (gestures, shape corrections, etc.)
        await self._direct_broadcast(message)

    async def _direct_broadcast(self, message: dict):
        """Send message directly to all browser clients, purging inactive connections."""
        dead: List[WebSocket] = []
        for ws in self.browsers:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    if ws in self.browsers:
                        self.browsers.remove(ws)

    async def _process_camera_queue(self):
        """
        Background task to broadcast camera frames when drawing is idle.
        Strokes take priority: camera frames only sent if no stroke in 50ms.
        Aggressively drops frames to prevent buildup and lag.
        """
        loop = asyncio.get_event_loop()
        while True:
            try:
                frame = await self.camera_queue.get()
                now = loop.time()
                time_since_stroke = now - self.last_stroke_time
                
                # STROKE PRIORITY: if stroke was recent (< 50ms), skip frame entirely
                if time_since_stroke < 0.05:
                    # Drop this frame, don't buffer it
                    self.camera_queue.task_done()
                    await asyncio.sleep(0.001)
                    continue
                
                # Safe to send: strokes are not active
                await self._direct_broadcast(frame)
                self.camera_queue.task_done()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"[WebSocket] Camera queue error: {e}")
                await asyncio.sleep(0.01)

    async def send_to_engine(self, message: dict):
        """
        Forward a message to the engine client.
        Used for browser → engine commands (e.g., clear, tool changes).
        """
        if self.engine:
            try:
                await self.engine.send_json(message)
            except Exception:
                await self.disconnect_engine()

    @property
    def engine_connected(self) -> bool:
        return self.engine is not None

    @property
    def browser_count(self) -> int:
        return len(self.browsers)


# Singleton instance used across the app
manager = WebSocketManager()
