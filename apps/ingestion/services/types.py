from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    """A unit of loaded text with the location it came from (a PDF page or a web page)."""

    text: str
    page: int | None = None
    url: str | None = None
    title: str | None = None
