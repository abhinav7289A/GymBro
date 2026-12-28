"""Run the daily agent once, from the backend folder: python scripts/daily_agent.py

It uses the real Sarvam, and publishes a lesson if every check passes. Safe to repeat: it does
nothing more for lessons once today has one.
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db import create_tables  # noqa: E402
from app.services import agent  # noqa: E402

if __name__ == "__main__":
    create_tables()  # AI usage is counted in the database
    result = agent.run()
    print("\n".join(result["log"]))
    raise SystemExit(0 if result["ok"] else 1)
