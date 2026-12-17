from pathlib import Path

import pytest

from apps.ingestion.services.loaders import EmptyDocument, UnsupportedFileType, load_file
from tests.factories import make_docx, make_pdf


def test_load_markdown_and_text(tmp_path: Path):
    md = tmp_path / "notes.md"
    md.write_text("# Title\n\nSome **markdown**.", encoding="utf-8")
    txt = tmp_path / "notes.txt"
    txt.write_bytes("Caf\xe9 menu".encode("cp1252"))

    assert load_file(md)[0].text.startswith("# Title")
    assert load_file(txt)[0].text == "Café menu"


def test_load_pdf_keeps_page_numbers(tmp_path: Path):
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(make_pdf(["Revenue grew in the first quarter.", "Costs fell in the second quarter."]))

    sections = load_file(pdf)
    assert [s.page for s in sections] == [1, 2]
    assert "Revenue grew" in sections[0].text
    assert "Costs fell" in sections[1].text


def test_load_docx_keeps_headings_and_tables(tmp_path: Path):
    path = tmp_path / "guide.docx"
    path.write_bytes(make_docx())

    text = load_file(path)[0].text
    assert "# Onboarding" in text
    assert "Bring your laptop on day one." in text
    assert "Plan | Price" in text


def test_unsupported_and_empty_files(tmp_path: Path):
    exe = tmp_path / "tool.exe"
    exe.write_bytes(b"MZ")
    with pytest.raises(UnsupportedFileType):
        load_file(exe)

    empty = tmp_path / "empty.md"
    empty.write_text("   \n", encoding="utf-8")
    with pytest.raises(EmptyDocument):
        load_file(empty)
