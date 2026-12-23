#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv not found; installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
  echo "Created .env from .env.example (zero-key free defaults enabled)."
fi

echo "Syncing Python dependencies..."
uv sync --extra dev

echo "Starting Catalog to Reels Autopilot at http://${HOST:-127.0.0.1}:${PORT:-8000}"
echo "Demo logins:"
echo "  Brand A (Apex Studio): apex@demo.local / apex-demo-123"
echo "  Brand B (Luma Goods):  luma@demo.local / luma-demo-123"
exec uv run uvicorn app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
