from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile

from apps.ingestion.services.pipeline import ingest_document
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore


@pytest.fixture(autouse=True)
def clean_state() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()
    client = vectorstore.get_client()
    for collection in client.list_collections():
        client.delete_collection(collection if isinstance(collection, str) else collection.name)


@pytest.fixture
def kb(db) -> KnowledgeBase:
    return KnowledgeBase.objects.create(name="Acme Handbook", description="Test KB")


@pytest.fixture
def add_text_document(db) -> Callable[..., Document]:
    """Create a .md document in a KB and ingest it synchronously."""

    def _add(knowledge_base: KnowledgeBase, name: str, text: str) -> Document:
        document = Document.objects.create(
            knowledge_base=knowledge_base,
            name=name,
            source_type=Document.SourceType.FILE,
            file=ContentFile(text.encode(), name=f"{name}.md"),
        )
        result = ingest_document(document.pk)
        assert result is not None
        assert result.status == Document.Status.READY, result.error
        return result

    return _add


HANDBOOK = {
    "Vacation policy": (
        "# Vacation policy\n\nFull-time employees receive 25 days of paid vacation per year. "
        "Vacation requests must be submitted in the HR portal at least two weeks in advance. "
        "Unused vacation days can be carried over until March 31 of the following year."
    ),
    "Expense policy": (
        "# Expenses\n\nMeals during business travel are reimbursed up to 60 euros per day. "
        "Submit receipts within 30 days through the finance app. Taxi rides need a receipt."
    ),
    "IT security": (
        "# Security\n\nLaptops must use full-disk encryption. Passwords need at least 14 characters. "
        "Report a lost device to the IT helpdesk within one hour."
    ),
}


@pytest.fixture
def handbook_kb(kb, add_text_document) -> KnowledgeBase:
    for name, text in HANDBOOK.items():
        add_text_document(kb, name, text)
    return kb
