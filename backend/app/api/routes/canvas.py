"""
backend/app/api/routes/canvas.py
=================================
AASB — Canvas REST API Routes

Provides simple REST endpoints for canvas operations.
The real-time drawing happens via WebSocket; these endpoints
are for auxiliary operations (clear, export state).
"""

from fastapi import APIRouter

router = APIRouter()


@router.post("/clear")
def clear_canvas():
    """
    Signal a canvas clear. The actual clear is handled by the
    WebSocket broadcast — this endpoint is for REST clients.
    """
    return {"status": "cleared"}


@router.get("/state")
def get_canvas_state():
    """
    Returns basic canvas metadata.
    The actual canvas pixels live in the browser (HTML5 canvas)
    and the engine's internal NumPy array.
    """
    return {
        "width": 640,
        "height": 480,
        "format": "html5_canvas",
    }
