from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("CONFIG_DIR", str(ROOT_DIR / "config"))

from app.core.database import engine
from app.main import app
from app.models import Base

# Ensure schema exists when connecting to a fresh managed Postgres database on Vercel
Base.metadata.create_all(bind=engine)
