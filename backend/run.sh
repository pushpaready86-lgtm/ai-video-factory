#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
. .venv/bin/activate
# Binds to localhost only. For access from another device use an HTTPS reverse proxy; never expose plain HTTP to the internet.
exec uvicorn app.main:app_factory --factory --host "${AVF_HOST:-127.0.0.1}" --port "${AVF_PORT:-8000}"
