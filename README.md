<![CDATA[# AASB — AI Air Smartboard

> **Real-time gesture-driven virtual smartboard powered by computer vision and AI.**

AASB turns your webcam into an interactive whiteboard. Point your finger in the air to draw, spread your hand to erase, and let AI correct your shapes — all in real time, streamed directly to your browser.

---

## ✨ Features

| Feature | Description |
|---|---|
| ✋ Hand Tracking | MediaPipe-powered 21-landmark hand detection at 30 fps |
| ✏️ Air Draw | Draw on a virtual canvas by moving your index finger |
| 🔷 Shape Correction | Rough circles become perfect circles, wobbly lines snap straight |
| 🧲 Snap-to-Grid | Shapes auto-align to a configurable grid |
| 🤖 AI Notes | Anthropic Claude integration for smart note summarization |
| 🌐 Real-time Sync | WebSocket-based streaming from engine → backend → browser |
| 🖥️ Headless Engine | Engine runs as a subprocess — no GUI window needed in production |

---

## 🏗️ Architecture

```
┌──────────────┐   WebSocket    ┌──────────────┐   WebSocket    ┌──────────────┐
│              │  /ws/engine    │              │  /ws/browser   │              │
│    Engine    │ ──────────────▶│   Backend    │ ──────────────▶│   Frontend   │
│  (Python)    │   hand data    │  (FastAPI)   │   draw cmds    │  (React)     │
│              │                │              │                │              │
│  • MediaPipe │                │  • REST API  │                │  • Canvas    │
│  • OpenCV    │                │  • WS Hub    │                │  • AI Notes  │
│  • Gesture   │                │  • Static    │                │  • Controls  │
│    Engine    │                │    Serving   │                │              │
└──────────────┘                └──────────────┘                └──────────────┘
       ▲                                                              │
       │                    Camera Feed                               │
       └──────────────────── (webcam) ────────────────────────────────┘
                                                          User interacts via browser
```

---

## 📋 Prerequisites

- **Python 3.11+** with `pip`
- **Node.js 18+** with `npm`
- **Webcam** (built-in or USB)
- macOS, Linux, or Windows (WSL2 recommended on Windows)

---

## 🚀 Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/your-username/AASB.git
cd AASB

# 2. Set up Python virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install backend + engine dependencies
pip install -r backend/requirements.txt

# 4. Install frontend dependencies
cd frontend && npm install && cd ..

# 5. (Optional) Configure AI features
cp frontend/.env.example frontend/.env
# Edit frontend/.env and add your Anthropic API key

# 6. Build & run (production mode)
chmod +x start.sh
./start.sh
```

Open **http://localhost:8000** in your browser.

---

## 🛠️ Development Mode

For active development, run each component separately in its own terminal:

**Terminal 1 — Backend:**
```bash
source .venv/bin/activate
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 — Frontend (Vite dev server):**
```bash
cd frontend
npm run dev
```

**Terminal 3 — Engine (standalone, optional):**
```bash
source .venv/bin/activate
python -m engine.main --headless
```

> **Note:** In development mode, the backend auto-starts the engine as a subprocess.
> You only need Terminal 3 if you want to run the engine independently.

---

## 🤚 Gesture Guide

| Gesture | Fingers | Action |
|---|---|---|
| ✌️ Draw | Index + Middle up | Draw on canvas |
| 🖐️ Erase | All fingers spread | Erase at cursor position |
| ✊ Idle | Fist (all fingers down) | Pause — no drawing |
| ☝️ Point | Index finger only | Move cursor without drawing |

---

## 📡 API Endpoints

### REST

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check probe |
| `GET` | `/api/status` | Engine status + connected clients |
| `POST` | `/api/engine/start` | Start the engine subprocess |
| `POST` | `/api/engine/stop` | Stop the engine subprocess |

### WebSocket

| Endpoint | Client | Description |
|---|---|---|
| `/ws/engine` | Engine | Engine sends hand-tracking events |
| `/ws/browser` | Browser | Browser receives events, sends commands |
| `/ws` | Browser | Legacy endpoint (alias for `/ws/browser`) |

---

## 🐳 Docker

### Build & Run

```bash
docker compose up --build
```

### Production Deployment

```bash
docker compose up -d
```

> **⚠️ Note:** The Docker container runs the engine in headless mode.
> Webcam passthrough requires `--device /dev/video0` on Linux
> or equivalent configuration on other platforms.

---

## 📁 Project Structure

```
AASB/
├── backend/                  # FastAPI backend server
│   ├── app/
│   │   ├── core/
│   │   │   ├── config.py     # Central configuration
│   │   │   └── websocket.py  # WebSocket connection manager
│   │   └── main.py           # FastAPI app + engine process manager
│   ├── requirements.txt      # Python dependencies
│   └── tests/                # Backend test suite
├── engine/                   # Computer vision engine
│   ├── gesture_engine/       # Hand gesture recognition
│   ├── shape_engine/         # Shape detection & correction
│   ├── stroke_engine/        # Stroke processing
│   ├── preprocessing/        # Image preprocessing pipeline
│   ├── evaluation/           # Accuracy benchmarks
│   ├── tests/                # Engine test suite
│   └── main.py               # Engine entry point
├── frontend/                 # React + Vite frontend
│   ├── src/                  # React components & hooks
│   ├── public/               # Static assets
│   ├── .env.example          # Environment variable template
│   └── package.json          # Node.js dependencies
├── docs/                     # Documentation & research notes
├── research/                 # Research papers & references
├── scripts/                  # Utility scripts
├── logs/                     # Runtime log files
├── Dockerfile                # Production container image
├── docker-compose.yml        # Container orchestration
├── start.sh                  # Production start script
└── README.md                 # This file
```

---

## ⚙️ Environment Variables

### Frontend (`frontend/.env`)

| Variable | Required | Description |
|---|---|---|
| `VITE_ANTHROPIC_API_KEY` | For AI features | Anthropic Claude API key for smart notes |

Create from template:
```bash
cp frontend/.env.example frontend/.env
```

### Backend

Backend configuration is managed via `backend/app/core/config.py`. Key settings:

| Setting | Default | Description |
|---|---|---|
| `HOST` | `0.0.0.0` | Server bind address |
| `PORT` | `8000` | Server port |
| `CANVAS_W` | `640` | Canvas width (must match engine) |
| `CANVAS_H` | `480` | Canvas height (must match engine) |

---

## 📄 License

This project is part of an academic research initiative. License TBD.

---

<p align="center">
  Built with ❤️ using MediaPipe, FastAPI, React, and Claude
</p>
]]>




Teen alag terminals mein:

Terminal 1 — Backend:

bashcd /Users/yashkhadgi/AASB
source .venv/bin/activate
uvicorn backend.app.main:app --reload --port 8000

Terminal 2 — Frontend:

bashcd /Users/yashkhadgi/AASB/frontend
npm run dev

Terminal 3 — Engine:

bashcd /Users/yashkhadgi/AASB
source .venv/bin/activate
python engine/main.py

Phir browser mein http://localhost:5173 kholo.