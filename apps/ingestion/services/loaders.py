"""File loaders: bytes on disk -> sections of text with page metadata."""

from __future__ import annotations

from pathlib import Path

from apps.ingestion.services.types import Section


class UnsupportedFileType(ValueError):
    pass


class EmptyDocument(ValueError):
    pass


def load_file(path: Path | str) -> list[Section]:
    path = Path(path)
    loader = {
        ".pdf": load_pdf,
        ".docx": load_docx,
        ".txt": load_text,
        ".md": load_text,
    }.get(path.suffix.lower())
    if loader is None:
        raise UnsupportedFileType(f"Unsupported file type: {path.suffix or 'none'}")
    sections = [s for s in loader(path) if s.text.strip()]
    if not sections:
        raise EmptyDocument("No extractable text found (scanned PDFs need OCR first).")
    return sections


def load_pdf(path: Path) -> list[Section]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return [Section(text=page.extract_text() or "", page=number) for number, page in enumerate(reader.pages, start=1)]


def load_docx(path: Path) -> list[Section]:
    import docx

    document = docx.Document(str(path))
    lines: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
        if style.startswith("heading"):
            level = style.removeprefix("heading").strip()
            hashes = "#" * int(level) if level.isdigit() else "#"
            lines.append(f"\n{hashes} {text}")
        else:
            lines.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return [Section(text="\n".join(lines))]


def load_text(path: Path) -> list[Section]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return [Section(text=raw.decode(encoding))]
        except UnicodeDecodeError:
            continue
    return [Section(text=raw.decode("utf-8", errors="replace"))]
