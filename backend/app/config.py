"""Paths and settings shared by the backend. Settings come from environment variables (see .env.example)."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
MODELS_DIR = PROJECT_DIR / "models"
WEBSITE_DIR = PROJECT_DIR / "frontend" / "dist"  # built React app (npm run build)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'incidentiq.db'}")
CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
).split(",")

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))
MAX_UPLOAD_ROWS = 200_000
UPLOAD_CHUNK_SIZE = 10_000  # rows classified and inserted per step, keeps memory use flat
