"""A dependency-free embedding model used when no Gemini key is configured.

It hashes word unigrams and bigrams into a fixed-size vector (the "hashing trick")
with sub-linear term frequency and L2 normalisation. That is lexical search, not
semantic search, but it is deterministic, instant and good enough to run the demo
and the test suite offline.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import re

from langchain_core.embeddings import Embeddings

_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset(
    (
        "a an and are as at be but by can do does for from has have how i if in is it its my of on or our so "
        "than that the their them then there these they this to was we what when where which who why will with "
        "you your yours me about into cannot am been being did doing would should could just also any all not no"
    ).split()
)


# A handful of synonyms common in help-center questions ("how much does it cost?").
SYNONYMS = {"cost": "price", "costs": "price", "fee": "price", "fees": "price", "pricing": "price"}


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens without stopwords, with a light plural/suffix stem."""
    tokens = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if raw in STOPWORDS or len(raw) < 2:
            continue
        tokens.append(stem(SYNONYMS.get(raw, raw)))
    return tokens


def stem(word: str) -> str:
    for suffix in ("ing", "ies", "es", "s", "ed"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)] + ("y" if suffix == "ies" else "")
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


class HashingEmbeddings(Embeddings):
    """Deterministic bag-of-words embeddings (no network, no model download)."""

    def __init__(self, dimensions: int = 512) -> None:
        self.dimensions = dimensions

    def _bucket(self, feature: str) -> tuple[int, float]:
        digest = hashlib.md5(feature.encode("utf-8"), usedforsecurity=False).digest()
        index = int.from_bytes(digest[:4], "little") % self.dimensions
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        return index, sign

    def _embed(self, text: str) -> list[float]:
        tokens = tokenize(text)
        features = tokens + [f"{a}_{b}" for a, b in itertools.pairwise(tokens)]
        counts: dict[str, int] = {}
        for feature in features:
            counts[feature] = counts.get(feature, 0) + 1

        vector = [0.0] * self.dimensions
        for feature, count in counts.items():
            index, sign = self._bucket(feature)
            weight = 1.0 + math.log(count)
            # Bigrams are rarer and more specific; weight them a little higher.
            vector[index] += sign * weight * (1.3 if "_" in feature else 1.0)

        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            # Chroma rejects all-zero vectors under cosine distance.
            vector[0] = 1.0
            return vector
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
