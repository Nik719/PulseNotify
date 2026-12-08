"""
Zero-dependency quick start — SQLite + eager Celery (no Docker/Redis needed).

Use this to try the app instantly:
    DJANGO_SETTINGS_MODULE=pulsenotify.settings.local_sqlite python manage.py runserver

Celery tasks execute synchronously in-process, so `check_prices` can be run
from `manage.py shell` without a worker. For the full async experience use
`local.py` with Docker Compose (Postgres + Redis) as described in the README.
"""
from .base import *  # noqa: F401,F403

DEBUG = True

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",  # noqa: F405
    }
}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# No Redis in this mode — use an in-process cache.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
