"""Single-command entrypoint to launch the RoadGuard application.

Checks environment, initializes database, verifies model weights,
and starts the FastAPI web server on http://127.0.0.1:8000.
"""
import os
import subprocess
import sys
from pathlib import Path

# Ensure project root is in sys.path
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# If running with external python, auto-delegate to virtual environment python
venv_python = _ROOT / ".venv" / "Scripts" / "python.exe"
if venv_python.exists() and sys.executable.lower() != str(venv_python).lower():
    subprocess.run([str(venv_python), str(__file__)] + sys.argv[1:])
    sys.exit(0)

import uvicorn
from src import config
from src.database import init_db
from src.train import train_model


def main():
    print("=" * 65)
    print("      ROADGUARD LIVE — HIGHWAY SAFETY & TRIAGE PLATFORM")
    print("=" * 65)

    # 1. Initialize Database Tables
    print("[1/3] Checking database tables...")
    init_db()
    print("      Database verified: data/roadguard.db")

    # 2. Check / Train ML Model
    print("[2/3] Verifying machine learning model weights...")
    if not config.MODEL_PATH.exists():
        print("      Model artifact missing. Initiating training...")
        train_model()
    else:
        print(f"      Model weights verified: {config.MODEL_PATH.name}")

    # 3. Launch Web Server
    print("[3/3] Launching web server & interactive dashboard...")
    print("\n" + "-" * 65)
    print("  >> Web Dashboard : http://127.0.0.1:8000")
    print("  >> Swagger Docs   : http://127.0.0.1:8000/docs")
    print("  >> API Health    : http://127.0.0.1:8000/health")
    print("-" * 65 + "\n")

    uvicorn.run("src.api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
