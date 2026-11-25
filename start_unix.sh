#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --timeout 120 --retries 8 -r requirements.txt
.venv/bin/python manage.py init
.venv/bin/python manage.py seed
.venv/bin/python manage.py check
echo "Open http://127.0.0.1:8000/login . Press Ctrl+C to stop."
exec .venv/bin/python -m uvicorn riverside.web:app --host 127.0.0.1 --port 8000
