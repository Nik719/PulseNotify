"""
Shared configuration for all environments.

Environment-specific overrides live in local.py / production.py / test.py.
All secrets come from the environment (.env) — never hardcode them here.
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "insecure-dev-only-key")

DEBUG = False

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "pulse.apps.PulseConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "pulsenotify.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "frontend"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "pulsenotify.wsgi.application"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# REST framework — JWT everywhere by default; public views opt out explicitly.
# A custom exception handler guarantees one consistent error envelope.
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "EXCEPTION_HANDLER": "pulse.exceptions.consistent_exception_handler",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"

CELERY_BEAT_SCHEDULE = {
    "check-flight-prices-every-minute": {
        "task": "pulse.tasks.check_prices",
        "schedule": 60.0,  # every 60 seconds
    },
}

# Base URL the Celery task uses to call our own mock price feed.
PRICE_FEED_BASE_URL = os.environ.get("PRICE_FEED_BASE_URL", "http://localhost:8000")
# Live price lookups can take several seconds on a cache miss, so give the
# Celery task enough time to wait for its own price feed.
PRICE_FEED_TIMEOUT_SECONDS = 30

# ---------------------------------------------------------------------------
# Price source — "serpapi" for live Google Flights prices, "mock" for the
# simulated feed. Defaults to serpapi as soon as SERPAPI_API_KEY is set.
# ---------------------------------------------------------------------------
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "").strip()
PRICE_PROVIDER = os.environ.get("PRICE_PROVIDER", "").strip().lower() or (
    "serpapi" if SERPAPI_API_KEY else "mock"
)
SERPAPI_TIMEOUT_SECONDS = 25
# Free SerpApi plan = 250 searches/month. 6h cache = ~120 searches/month per route.
LIVE_PRICE_CACHE_SECONDS = int(os.environ.get("LIVE_PRICE_CACHE_SECONDS", 6 * 60 * 60))
LIVE_PRICE_ERROR_CACHE_SECONDS = 10 * 60
# Alerts have no travel date, so live prices are for a flight this many days out.
LIVE_PRICE_DAYS_AHEAD = int(os.environ.get("LIVE_PRICE_DAYS_AHEAD", 1))

# Shared cache (Redis) so the web server and Celery worker see the same live prices.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.environ.get("CACHE_URL", "redis://localhost:6379/1"),
    }
}

# ---------------------------------------------------------------------------
# Logging — structured, consistent, and useful in every environment.
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} {levelname} [{name}] {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "loggers": {
        "pulse": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
}
