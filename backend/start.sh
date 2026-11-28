#!/bin/sh
# Fly.io entrypoint.
#
# Web, Celery worker and Celery beat run in the SAME container on purpose:
# they all need the one SQLite file on the /data volume, and beat uses the
# DB-backed scheduler (django_celery_beat) while results are stored via
# django-db. Splitting them into separate Machines would give each its own
# copy of the database.
set -e

echo "Running database migrations..."
python manage.py migrate --no-input

echo "Collecting static files..."
python manage.py collectstatic --no-input

celery -A core worker --loglevel=info --concurrency=1 --logfile=- &
celery -A core beat --loglevel=info \
    --scheduler django_celery_beat.schedulers:DatabaseScheduler \
    --logfile=- &

exec gunicorn core.wsgi:application \
    --bind 0.0.0.0:8080 \
    --workers 1 \
    --timeout 120 \
    --log-file -
