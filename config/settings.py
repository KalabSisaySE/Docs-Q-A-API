"""Django settings for the Docs Q&A project.

Every deploy-specific value comes from environment variables so the same image
runs locally, in Docker and on Render. See `.env.example` for the full list.
"""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value not in (None, "") else default


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# --- Core -------------------------------------------------------------------

DEBUG = env_bool("DEBUG", False)
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("SECRET_KEY must be set when DEBUG is off.")
    SECRET_KEY = "dev-only-insecure-secret-key"  # noqa: S105 - local development only

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# Render injects the public hostname of the service; trust it automatically.
RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "channels",
    "apps.knowledge",
    "apps.ingestion",
    "apps.chat",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.knowledge.context_processors.site",
            ],
        },
    },
]

# --- Storage ----------------------------------------------------------------

# Everything that must survive a restart (SQLite file, Chroma index, uploads)
# lives under DATA_DIR so a single volume / disk can be mounted there.
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{DATA_DIR / 'db.sqlite3'}",
        conn_max_age=60,
    )
}
if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    # Background ingestion threads write while requests read; wait instead of failing.
    DATABASES["default"].setdefault("OPTIONS", {})["timeout"] = 20

MEDIA_ROOT = DATA_DIR / "media"
MEDIA_URL = "/media/"

CHROMA_DIR = Path(os.environ.get("CHROMA_DIR", DATA_DIR / "chroma"))

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "docsqa",
    }
}

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- Security (production) --------------------------------------------------

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Behind Render / a reverse proxy the client IP is in X-Forwarded-For.
TRUST_PROXY_HEADERS = env_bool("TRUST_PROXY_HEADERS", bool(RENDER_EXTERNAL_HOSTNAME))

# --- RAG / LLM ----------------------------------------------------------------

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# "gemini" uses Google Gemini; "offline" uses a local extractive model and hashing
# embeddings so the app (and the test suite) runs without any API key.
LLM_PROVIDER = os.environ.get("LLM_PROVIDER") or ("gemini" if GEMINI_API_KEY else "offline")
GEMINI_CHAT_MODEL = os.environ.get("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBEDDING_MODEL = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
GEMINI_EMBEDDING_DIMENSIONS = env_int("GEMINI_EMBEDDING_DIMENSIONS", 768)
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.1"))

CHUNK_SIZE = env_int("CHUNK_SIZE", 1000)
CHUNK_OVERLAP = env_int("CHUNK_OVERLAP", 150)
RAG_TOP_K = env_int("RAG_TOP_K", 4)
# Chunks below this cosine relevance are dropped before prompting. 0 keeps everything
# and lets the prompt's "say you don't know" rule decide.
RAG_MIN_RELEVANCE = float(os.environ.get("RAG_MIN_RELEVANCE", "0.05" if LLM_PROVIDER == "offline" else "0"))
CHAT_HISTORY_TURNS = env_int("CHAT_HISTORY_TURNS", 3)
CHAT_MAX_QUESTION_CHARS = env_int("CHAT_MAX_QUESTION_CHARS", 1000)

# --- Ingestion ----------------------------------------------------------------

MAX_UPLOAD_MB = env_int("MAX_UPLOAD_MB", 10)
ALLOWED_UPLOAD_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")
CRAWL_MAX_PAGES = env_int("CRAWL_MAX_PAGES", 30)
CRAWL_TIMEOUT_SECONDS = env_int("CRAWL_TIMEOUT_SECONDS", 10)
# Tests flip this on so ingestion runs inline instead of in a worker thread.
INGESTION_SYNC = env_bool("INGESTION_SYNC", False)
INGESTION_WORKERS = env_int("INGESTION_WORKERS", 2)

# --- Public demo protection ------------------------------------------------------

# "<requests>/<seconds>" per client IP.
CHAT_RATE_LIMIT = os.environ.get("CHAT_RATE_LIMIT", "20/60")
UPLOAD_RATE_LIMIT = os.environ.get("UPLOAD_RATE_LIMIT", "20/3600")
PUBLIC_UPLOADS_ENABLED = env_bool("PUBLIC_UPLOADS_ENABLED", True)

DEMO_KB_SLUG = "fernway-help-center"
DEMO_PUBLIC_KEY = os.environ.get("DEMO_PUBLIC_KEY", "fernway-demo")
DEMO_DATA_DIR = BASE_DIR / "demo_data" / "fernway"

SITE_NAME = "DocsQA"
GITHUB_URL = os.environ.get("GITHUB_URL", "https://github.com/KalabSisaySE/Docs-Q-A-API")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "httpx": {"level": "WARNING"},
        "chromadb": {"level": "WARNING"},
    },
}
