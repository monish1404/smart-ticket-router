"""Shared setup for the tests. pytest runs this file first, automatically.

We point the app at a temporary test database BEFORE importing it,
so running the tests never touches your real data/incidentiq.db.
To run the same tests against an empty PostgreSQL database, set TEST_DATABASE_URL
(e.g. postgresql+psycopg://user:password@localhost:5432/incidentiq_test). The tests delete its data.
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

TEST_DB = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", f"sqlite:///{TEST_DB}")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so "import backend" works

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    # "with" runs the app's startup (loads the model) and shutdown, like the real server.
    with TestClient(app) as c:
        yield c
