"""Vercel entrypoint for the FastAPI backend.

Vercel looks for a FastAPI `app` in a root-level index.py/app.py/main.py. The backend lives
in backend/ and uses flat imports (`from models import ...`), so put that folder on the
import path and re-export its app. Locally, keep running `uvicorn app:app` from backend/.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

from app import app  # noqa: E402,F401  (the FastAPI instance Vercel serves)
from database import init_db  # noqa: E402

# Create tables at cold start rather than relying on lifespan events under serverless.
init_db()
