"""Entry point for the Vercel deployment (the public demo).

Vercel looks for a file named index.py with a FastAPI object called `app`. It is the same app as locally;
backend/app/config.py notices it runs on Vercel and switches to demo mode (see README, "Live demo").
"""
from backend.app.main import app  # noqa: F401
