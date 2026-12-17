"""Model factories. The rest of the code only sees LangChain interfaces."""

from __future__ import annotations

from functools import lru_cache

from django.conf import settings
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from services.hashing_embeddings import HashingEmbeddings
from services.offline_llm import OfflineExtractiveChatModel

OFFLINE_EMBEDDING_SIGNATURE = "offline-hash-512"


def embedding_signature() -> str:
    """Identifies the embedding space. Vectors from different spaces never mix:
    each signature gets its own Chroma collection per knowledge base."""
    if settings.LLM_PROVIDER == "gemini":
        return f"gemini-{settings.GEMINI_EMBEDDING_MODEL}-{settings.GEMINI_EMBEDDING_DIMENSIONS}"
    return OFFLINE_EMBEDDING_SIGNATURE


@lru_cache(maxsize=4)
def _embeddings_for(signature: str) -> Embeddings:
    if signature.startswith("gemini-"):
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(
            model=settings.GEMINI_EMBEDDING_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            output_dimensionality=settings.GEMINI_EMBEDDING_DIMENSIONS,
        )
    return HashingEmbeddings(dimensions=512)


def get_embeddings() -> Embeddings:
    return _embeddings_for(embedding_signature())


def get_chat_model() -> BaseChatModel:
    if settings.LLM_PROVIDER == "gemini":
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("LLM_PROVIDER is 'gemini' but GEMINI_API_KEY is not set.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.GEMINI_CHAT_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=settings.LLM_TEMPERATURE,
            max_retries=2,
        )
    return OfflineExtractiveChatModel()
