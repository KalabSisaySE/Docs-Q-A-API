from apps.ingestion.services.chunking import chunk_sections
from apps.ingestion.services.cleaning import clean_text
from apps.ingestion.services.types import Section


def test_clean_text_normalises_whitespace_and_hyphenation():
    raw = "Hello\u00a0\u00a0world\r\n\r\n\r\n\r\nThis is a hyphen-\nated word.\x00\tTabs\t\there"
    cleaned = clean_text(raw)
    assert cleaned == "Hello world\n\nThis is a hyphenated word. Tabs here"


def test_clean_text_strips_and_keeps_paragraphs():
    assert clean_text("  a  \n\n  b  ") == "a\n\nb"
    assert clean_text("") == ""


def test_chunks_respect_size_and_overlap():
    sentence = "The quick brown fox jumps over the lazy dog. "
    text = sentence * 120  # ~5,400 characters
    chunks = chunk_sections([Section(text=text)], kb_id=1, document_id=7, doc_name="Fox", chunk_size=1000)

    assert len(chunks) >= 6
    assert all(len(c.page_content) <= 1000 for c in chunks)
    # Consecutive chunks overlap (~150 chars) so context is not lost at boundaries.
    first_tail = chunks[0].page_content[-60:]
    assert first_tail.strip()[:30] in chunks[1].page_content


def test_chunk_metadata_and_stable_ids():
    sections = [Section(text="Page one text. " * 10, page=1), Section(text="Page two text. " * 10, page=2)]
    chunks = chunk_sections(sections, kb_id=3, document_id=42, doc_name="Report.pdf")

    assert [c.metadata["chunk_id"] for c in chunks] == [f"42-{i}" for i in range(len(chunks))]
    assert {c.metadata["page"] for c in chunks} == {1, 2}
    for chunk in chunks:
        assert chunk.metadata["kb_id"] == 3
        assert chunk.metadata["document_id"] == 42
        assert chunk.metadata["doc_name"] == "Report.pdf"
        assert "url" not in chunk.metadata  # Chroma metadata cannot hold None


def test_chunk_keeps_source_url():
    chunks = chunk_sections(
        [Section(text="Pricing details for the API. " * 5, url="https://example.com/pricing", title="Pricing")],
        kb_id=1,
        document_id=1,
        doc_name="example.com",
    )
    assert chunks[0].metadata["url"] == "https://example.com/pricing"
    assert chunks[0].metadata["title"] == "Pricing"


def test_markdown_headings_are_preferred_split_points():
    text = "## Alpha\n" + ("alpha words here. " * 30) + "\n## Beta\n" + ("beta words here. " * 30)
    chunks = chunk_sections([Section(text=text)], kb_id=1, document_id=1, doc_name="d", chunk_size=600)
    assert any(c.page_content.startswith("## Beta") for c in chunks)


def test_empty_sections_produce_no_chunks():
    assert chunk_sections([Section(text="   \n  ")], kb_id=1, document_id=1, doc_name="empty") == []
