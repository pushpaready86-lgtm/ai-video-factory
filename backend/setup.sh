#!/usr/bin/env bash
# Backend setup for Ubuntu (including Ubuntu inside Termux proot-distro). Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "python3 is required (sudo apt install python3 python3-venv)"; exit 1; }
command -v ffmpeg  >/dev/null || { echo "ffmpeg is required (sudo apt install ffmpeg)"; exit 1; }
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
  KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  sed -i "s|^AVF_API_KEY=.*|AVF_API_KEY=${KEY}|" .env
  chmod 600 .env
  echo "Created .env with a new API key. Keep it private; the app will ask for it."
fi
python3 - <<'PY'
from app.config import Settings, load_dotenv
from app.db import Database
from pathlib import Path
load_dotenv(Path(".env")); s = Settings.from_env(); s.data_dir.mkdir(parents=True, exist_ok=True)
db = Database(s.db_path); db.init(); print("Database ready:", s.db_path)
PY
echo "Run:  ./run.sh     Docs: http://127.0.0.1:8000/docs     Health: http://127.0.0.1:8000/health"
