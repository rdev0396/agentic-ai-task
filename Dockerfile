FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-dejavu-core \
    libglib2.0-0 \
    libgl1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml ./
RUN uv pip install --no-cache -r pyproject.toml 2>/dev/null || uv sync --no-dev --frozen || uv pip install --no-cache fastapi "uvicorn[standard]" pydantic httpx python-dotenv python-multipart pillow numpy opencv-python-headless imageio-ffmpeg edge-tts gradio-client langgraph langgraph-checkpoint-sqlite sqlalchemy

COPY app ./app
COPY scripts ./scripts
COPY .env.example ./

RUN mkdir -p /app/data /app/outputs

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
