#!/usr/bin/env sh
# Prepare the container, then hand off to the CMD (gunicorn).
set -e

echo "[entrypoint] applying migrations"
python manage.py migrate --noinput

echo "[entrypoint] ensuring cache table exists"
python manage.py createcachetable

echo "[entrypoint] collecting static files"
python manage.py collectstatic --noinput --clear

# Load the station dataset only when the table is empty, so restarts are cheap.
echo "[entrypoint] ensuring station data is loaded"
python manage.py load_stations --if-empty

echo "[entrypoint] starting: $*"
exec "$@"
