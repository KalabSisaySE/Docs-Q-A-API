"""Background execution for ingestion jobs.

A small in-process thread pool keeps uploads non-blocking without needing Redis
or Celery, which fits a single free-tier instance. The job is scheduled with
`transaction.on_commit` so the worker never reads a row that is not committed yet.
Set INGESTION_SYNC=1 (tests, management commands) to run inline instead.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import transaction

from apps.ingestion.services.pipeline import ingest_document

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None
_lock = threading.Lock()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(
                max_workers=settings.INGESTION_WORKERS,
                thread_name_prefix="ingestion",
            )
        return _executor


def enqueue_ingestion(document_id: int) -> None:
    if settings.INGESTION_SYNC:
        transaction.on_commit(lambda: ingest_document(document_id))
        return

    def submit() -> None:
        future = _get_executor().submit(ingest_document, document_id)
        future.add_done_callback(_log_crash)

    transaction.on_commit(submit)


def _log_crash(future) -> None:
    if exc := future.exception():
        logger.error("Ingestion worker crashed: %s", exc)
