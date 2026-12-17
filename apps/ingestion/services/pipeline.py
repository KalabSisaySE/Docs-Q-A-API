"""The ingestion pipeline: load -> clean -> chunk -> embed -> store.

Runs off the request path (see `runner.py`) and records progress on the
Document row so the UI can show pending / processing / ready / failed.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from django.db import close_old_connections
from django.utils import timezone

from apps.ingestion.services.chunking import chunk_sections
from apps.ingestion.services.crawler import crawl_site
from apps.ingestion.services.loaders import load_file
from apps.ingestion.services.types import Section
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore
from services.llm import embedding_signature

logger = logging.getLogger(__name__)

Crawler = Callable[[str], list[Section]]


def load_sections(document: Document, crawler: Crawler | None = None) -> list[Section]:
    if document.source_type == Document.SourceType.URL:
        return (crawler or crawl_site)(document.url)
    return load_file(document.file.path)


def _friendly_error(exc: Exception) -> str:
    message = str(exc) or exc.__class__.__name__
    return message[:500]


def ingest_document(document_id: int, crawler: Crawler | None = None) -> Document | None:
    """Ingest one document. Never raises: failures are stored on the row."""
    close_old_connections()
    try:
        document = Document.objects.select_related("knowledge_base").get(pk=document_id)
    except Document.DoesNotExist:
        logger.warning("Document %s disappeared before ingestion", document_id)
        return None

    kb = document.knowledge_base
    Document.objects.filter(pk=document.pk).update(status=Document.Status.PROCESSING, error="")
    try:
        sections = load_sections(document, crawler)
        chunks = chunk_sections(sections, kb_id=kb.pk, document_id=document.pk, doc_name=document.name)
        if not chunks:
            raise ValueError("The document produced no text chunks.")
        # Replace any previous vectors for this document (re-ingest / re-index).
        vectorstore.delete_document_chunks(kb.pk, document.pk)
        vectorstore.add_chunks(kb.pk, chunks)
    except Exception as exc:
        logger.exception("Ingestion failed for document %s", document.pk)
        Document.objects.filter(pk=document.pk).update(
            status=Document.Status.FAILED,
            error=_friendly_error(exc),
            updated_at=timezone.now(),
        )
    else:
        pages = len({s.url or s.page for s in sections if (s.url or s.page)})
        Document.objects.filter(pk=document.pk).update(
            status=Document.Status.READY,
            chunk_count=len(chunks),
            page_count=pages,
            error="",
            updated_at=timezone.now(),
        )
        KnowledgeBase.objects.filter(pk=kb.pk).update(index_signature=embedding_signature())
        logger.info("Ingested %s (%s chunks)", document.name, len(chunks))
    finally:
        close_old_connections()
    document.refresh_from_db()
    return document


def needs_reindex(kb: KnowledgeBase) -> bool:
    """True when the KB has documents indexed with a different embedding model."""
    return bool(kb.index_signature) and kb.index_signature != embedding_signature()
