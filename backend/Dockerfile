# Use official slim Python 3.11 image as a lightweight production container base
FROM python:3.11-slim

# Disable .pyc bytecode generation, enable immediate stdout/stderr logs, and skip pip cache to shrink image size
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install git (for cloning public GitHub repos) and build-essential (for native wheels if needed)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    # Remove apt lists to keep the final Docker layer minimal
    && rm -rf /var/lib/apt/lists/*

# Set container root directory
WORKDIR /app

# Copy only requirements first to leverage Docker layer caching during rebuilds
COPY backend/requirements.txt ./requirements.txt
# Upgrade pip and install all Python backend dependencies
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy backend application source code into container
COPY backend/ ./backend/
# Copy built-in Root Mind Exemplar sample repository for 1-click live demos
COPY sample_repos/ ./sample_repos/

# Switch working directory to backend where app.main lives
WORKDIR /app/backend

# Default port expected by Hugging Face Spaces (and overridden via $PORT on Render/Railway)
ENV PORT=7860
# Expose HTTP service port
EXPOSE 7860

# Start FastAPI with Uvicorn bound to all interfaces on the platform-assigned port
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
