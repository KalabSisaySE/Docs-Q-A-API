"""Chroma persistence: one collection per (knowledge base, embedding space)."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from django.conf import settings
from langchain_chroma import Chroma
from langchain_core.documents import Document

from services.llm import embedding_signature, get_embeddings

_client_lock = threading.Lock()
_clients: dict[str, chromadb.ClientAPI] = {}


def get_client() -> chromadb.ClientAPI:
    """One PersistentClient per directory, shared by all threads."""
    path = str(settings.CHROMA_DIR)
    with _client_lock:
        if path not in _clients:
            settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            _clients[path] = chromadb.PersistentClient(
                path=path,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        return _clients[path]


def collection_name(kb_id: int, signature: str | None = None) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", signature or embedding_signature()).strip("-")
    return f"kb{kb_id}_{slug}"[:60].strip("-_")


def get_store(kb_id: int) -> Chroma:
    return Chroma(
        client=get_client(),
        collection_name=collection_name(kb_id),
        embedding_function=get_embeddings(),
        collection_metadata={"hnsw:space": "cosine"},
    )


def add_chunks(kb_id: int, chunks: list[Document], batch_size: int = 64) -> int:
    """Embed and store chunks. Ids come from metadata so re-ingesting is idempotent."""
    store = get_store(kb_id)
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        store.add_documents(batch, ids=[c.metadata["chunk_id"] for c in batch])
    return len(chunks)


def delete_document_chunks(kb_id: int, document_id: int) -> None:
    client = get_client()
    for name in _collections_for_kb(kb_id):
        client.get_collection(name).delete(where={"document_id": document_id})


def delete_knowledge_base(kb_id: int) -> None:
    client = get_client()
    for name in _collections_for_kb(kb_id):
        client.delete_collection(name)


def count_chunks(kb_id: int, document_id: int | None = None) -> int:
    client = get_client()
    name = collection_name(kb_id)
    if name not in _collections_for_kb(kb_id):
        return 0
    collection = client.get_collection(name)
    if document_id is None:
        return collection.count()
    return len(collection.get(where={"document_id": document_id}, include=[])["ids"])


def _collections_for_kb(kb_id: int) -> list[str]:
    prefix = f"kb{kb_id}_"
    names = [c if isinstance(c, str) else c.name for c in get_client().list_collections()]
    return [n for n in names if n.startswith(prefix)]


@dataclass(frozen=True)
class ScoredChunk:
    text: str
    metadata: dict[str, Any]
    score: float


def search(kb_id: int, query: str, k: int) -> list[ScoredChunk]:
    if count_chunks(kb_id) == 0:
        return []
    # Collections use cosine distance (0 = identical, 2 = opposite); convert to a 0..1 similarity.
    results = get_store(kb_id).similarity_search_with_score(query, k=k)
    return [
        ScoredChunk(doc.page_content, dict(doc.metadata), max(0.0, min(1.0, 1.0 - float(distance))))
        for doc, distance in results
    ]
