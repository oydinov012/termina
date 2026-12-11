#!/bin/sh
# Konteyner ishga tushganda: migratsiyalar, kesh jadvali, statik fayllar.
set -e

python manage.py migrate --noinput
python manage.py createcachetable

if [ "${COLLECTSTATIC:-0}" = "1" ]; then
    python manage.py collectstatic --noinput
fi

if [ "${SEED_TASKS:-0}" = "1" ]; then
    python manage.py seed_tasks
fi

exec "$@"
