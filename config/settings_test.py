"""Test settings: offline models, temporary storage, inline ingestion."""

import os
import tempfile

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ["LLM_PROVIDER"] = "offline"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="docsqa-test-")
os.environ.pop("CHROMA_DIR", None)
os.environ.pop("DATABASE_URL", None)

from config.settings import *  # noqa: F403

DEBUG = False
INGESTION_SYNC = True
RAG_MIN_RELEVANCE = 0.05
CHAT_RATE_LIMIT = "1000/60"
UPLOAD_RATE_LIMIT = "1000/60"
PUBLIC_UPLOADS_ENABLED = True
TRUST_PROXY_HEADERS = False
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING = {"version": 1, "disable_existing_loggers": False}
STATIC_ROOT = os.path.join(os.environ["DATA_DIR"], "staticfiles")
os.makedirs(STATIC_ROOT, exist_ok=True)
