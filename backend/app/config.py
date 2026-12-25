"""Paths and settings shared by the backend. Settings come from environment variables (see .env.example)."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
MODELS_DIR = PROJECT_DIR / "models"
WEBSITE_DIR = PROJECT_DIR / "frontend" / "dist"  # built React app (npm run build)

# Vercel sets VERCEL=1. There the project folder is read-only, only /tmp can be written,
# and the site is public, so it runs as a demo with safer limits.
ON_VERCEL = bool(os.getenv("VERCEL"))
DEMO_MODE = os.getenv("DEMO_MODE", "1" if ON_VERCEL else "0") == "1"

_default_db = "sqlite:////tmp/incidentiq.db" if ON_VERCEL else f"sqlite:///{DATA_DIR / 'incidentiq.db'}"
DATABASE_URL = os.getenv("DATABASE_URL", _default_db)
CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
).split(",")

# Vercel accepts request bodies up to 4.5 MB, so the demo allows 4 MB uploads.
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "4" if ON_VERCEL else "50"))
MAX_UPLOAD_ROWS = int(os.getenv("MAX_UPLOAD_ROWS", "20000" if DEMO_MODE else "200000"))
UPLOAD_CHUNK_SIZE = 10_000  # rows classified and inserted per step, keeps memory use flat
