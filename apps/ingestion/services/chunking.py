"""Splitting sections into overlapping chunks that carry their citation metadata."""

from __future__ import annotations

from collections.abc import Sequence

from django.conf import settings
from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter

from apps.ingestion.services.cleaning import clean_text
from apps.ingestion.services.types import Section

# Markdown headings first, then paragraphs, lines, sentences, words.
SEPARATORS = ["\n## ", "\n### ", "\n# ", "\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", ""]


def make_splitter(chunk_size: int | None = None, chunk_overlap: int | None = None) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP if chunk_overlap is None else chunk_overlap,
        separators=SEPARATORS,
        keep_separator="start",
        strip_whitespace=True,
    )


def chunk_sections(
    sections: Sequence[Section],
    *,
    kb_id: int,
    document_id: int,
    doc_name: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[LCDocument]:
    """Clean, split and annotate. Each chunk gets a stable id `<document_id>-<n>`,
    so re-ingesting a document overwrites rather than duplicates its vectors."""
    splitter = make_splitter(chunk_size, chunk_overlap)
    chunks: list[LCDocument] = []
    for section in sections:
        text = clean_text(section.text)
        if not text:
            continue
        for piece in splitter.split_text(text):
            if len(piece.strip()) < 3:
                continue
            metadata: dict[str, str | int] = {
                "kb_id": kb_id,
                "document_id": document_id,
                "doc_name": doc_name,
                "chunk_index": len(chunks),
                "chunk_id": f"{document_id}-{len(chunks)}",
            }
            # Chroma metadata cannot hold None, so optional keys are only set when known.
            if section.page:
                metadata["page"] = section.page
            if section.url:
                metadata["url"] = section.url
            if section.title:
                metadata["title"] = section.title
            chunks.append(LCDocument(page_content=piece.strip(), metadata=metadata))
    return chunks
