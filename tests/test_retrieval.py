import pytest

from apps.ingestion.services.pipeline import ingest_document
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore
from services.hashing_embeddings import HashingEmbeddings, tokenize
from services.llm import OFFLINE_EMBEDDING_SIGNATURE
from services.retrieval import build_retrieval_query, retrieve

pytestmark = pytest.mark.django_db


def test_hashing_embeddings_are_normalised_and_deterministic():
    emb = HashingEmbeddings(dimensions=64)
    a, b = emb.embed_query("Vacation days per year"), emb.embed_query("Vacation days per year")
    assert a == b
    assert abs(sum(x * x for x in a) - 1.0) < 1e-6
    assert tokenize("The Vacations") == ["vacation"]


def test_ingestion_marks_document_ready_and_stores_chunks(handbook_kb):
    documents = list(handbook_kb.documents.all())
    assert all(d.status == Document.Status.READY and d.chunk_count >= 1 for d in documents)
    assert vectorstore.count_chunks(handbook_kb.pk) == sum(d.chunk_count for d in documents)
    handbook_kb.refresh_from_db()
    assert handbook_kb.index_signature == OFFLINE_EMBEDDING_SIGNATURE


@pytest.mark.parametrize(
    "question,expected",
    [
        ("How many vacation days do employees get?", "Vacation policy"),
        ("What is the daily limit for meals on business travel?", "Expense policy"),
        ("How long must passwords be?", "IT security"),
    ],
)
def test_retrieve_ranks_the_relevant_document_first(handbook_kb, question, expected):
    chunks = retrieve(handbook_kb.pk, question)
    assert chunks, "expected at least one chunk"
    assert chunks[0].doc_name == expected
    assert [c.number for c in chunks] == list(range(1, len(chunks) + 1))
    assert chunks[0].document_id is not None
    assert chunks[0].score > 0


def test_retrieve_filters_irrelevant_queries(handbook_kb):
    assert retrieve(handbook_kb.pk, "quantum chromodynamics gluon", min_relevance=0.2) == []


def test_retrieval_is_isolated_per_knowledge_base(handbook_kb, add_text_document):
    other = KnowledgeBase.objects.create(name="Other")
    add_text_document(other, "Recipes", "# Pancakes\n\nMix flour, eggs and milk, then fry the batter.")
    assert {c.doc_name for c in retrieve(other.pk, "vacation days")} <= {"Recipes"}
    assert "Recipes" not in {c.doc_name for c in retrieve(handbook_kb.pk, "pancakes flour eggs")}


def test_deleting_a_document_removes_its_vectors(handbook_kb):
    document = handbook_kb.documents.get(name="Vacation policy")
    vectorstore.delete_document_chunks(handbook_kb.pk, document.pk)
    assert vectorstore.count_chunks(handbook_kb.pk, document.pk) == 0
    assert all(c.doc_name != "Vacation policy" for c in retrieve(handbook_kb.pk, "vacation days"))


def test_reingesting_does_not_duplicate_chunks(handbook_kb):
    document = handbook_kb.documents.first()
    before = vectorstore.count_chunks(handbook_kb.pk)
    ingest_document(document.pk)
    assert vectorstore.count_chunks(handbook_kb.pk) == before


def test_failed_ingestion_is_recorded(kb):
    document = Document.objects.create(
        knowledge_base=kb, name="site", source_type=Document.SourceType.URL, url="https://example.com"
    )

    def broken_crawler(url):
        raise RuntimeError("network down")

    result = ingest_document(document.pk, crawler=broken_crawler)
    assert result.status == Document.Status.FAILED
    assert "network down" in result.error


def test_url_documents_cite_page_urls(kb):
    from apps.ingestion.services.types import Section

    document = Document.objects.create(
        knowledge_base=kb, name="docs.example.com", source_type=Document.SourceType.URL, url="https://docs.example.com"
    )
    sections = [
        Section(
            text="# Billing\n\nInvoices are sent on the first day of each month.",
            url="https://docs.example.com/billing",
        ),
        Section(text="# Login\n\nUse single sign-on to log in to the dashboard.", url="https://docs.example.com/login"),
    ]
    result = ingest_document(document.pk, crawler=lambda url: sections)
    assert result.status == Document.Status.READY
    assert result.page_count == 2
    chunks = retrieve(kb.pk, "When are invoices sent?")
    assert chunks[0].url == "https://docs.example.com/billing"
    assert chunks[0].location == "https://docs.example.com/billing"


def test_follow_up_queries_include_previous_question():
    history = [
        {"role": "user", "content": "What does the Pro plan include?"},
        {"role": "assistant", "content": "Unlimited pages [1]."},
    ]
    query = build_retrieval_query("And how much is it?", history)
    assert "Pro plan" in query and "how much" in query
    assert build_retrieval_query("Hi", []) == "Hi"
