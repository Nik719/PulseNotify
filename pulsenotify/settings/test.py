"""
Test settings — fast, hermetic, no external services.

SQLite in-memory DB, eager Celery (tasks run synchronously in-process),
weak password hasher for speed. Used by CI and `manage.py test --settings=...`.
"""
from .base import *  # noqa: F401,F403

DEBUG = False

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Run Celery tasks synchronously inside tests — no broker needed.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
