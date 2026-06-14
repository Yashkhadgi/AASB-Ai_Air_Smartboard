# ══════════════════════════════════════════════════════════════════════════════
# AASB — AI Air Smartboard
# Production Docker Image
# ══════════════════════════════════════════════════════════════════════════════

FROM python:3.11-slim AS builder

# System dependencies for OpenCV and MediaPipe
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js for frontend build
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Frontend deps + build
COPY frontend/package*.json ./frontend/
RUN cd frontend && npm ci --production=false

COPY frontend/ ./frontend/
RUN cd frontend && npm run build

# Copy the rest
COPY . .

# Create logs directory
RUN mkdir -p logs

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
