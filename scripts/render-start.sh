#!/usr/bin/env bash
# Start script for Render. The free plan has no persistent disk, so the SQLite
# file starts empty on every deploy; the demo button fills an account for
# whoever wants to look, and nothing here depends on old data existing.
set -euo pipefail

export PYTHONUNBUFFERED=1
PORT="${PORT:-10000}"
DB="${APPLYTRACK_DB:-applytrack.db}"
export APPLYTRACK_DB="$DB"

python -m applytrack init-db
# Housekeeping: drop demo sandboxes from earlier visits.
python -m applytrack cleanup-demo --days 7 || true

echo "applytrack: starting gunicorn on 0.0.0.0:$PORT"
exec gunicorn wsgi:app \
    --bind "0.0.0.0:$PORT" \
    --workers "${WEB_CONCURRENCY:-1}" \
    --threads 4 \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
