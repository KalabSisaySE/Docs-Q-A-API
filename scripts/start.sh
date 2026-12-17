#!/usr/bin/env sh
# Container entrypoint: prepare the database and demo data, then serve over ASGI.
set -e

python manage.py migrate --noinput

# The demo KB must never stop the site from booting (e.g. a bad API key).
python manage.py seed_demo || echo "WARNING: demo seeding failed; the app will start without it."
# Re-embed knowledge bases indexed with a different embedding model (e.g. after adding GEMINI_API_KEY).
python manage.py reindex || echo "WARNING: re-index failed."
# Finish uploads interrupted by a restart, in the background so the port opens quickly.
python manage.py resume_ingestion &

exec daphne --bind 0.0.0.0 --port "${PORT:-8000}" --proxy-headers config.asgi:application
