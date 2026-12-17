import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from apps.ingestion.services.types import Section
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore
from tests.factories import make_docx, make_pdf

pytestmark = pytest.mark.django_db

HTMX = {"HTTP_HX_REQUEST": "true"}


def upload(client, kb, *files):
    return client.post(reverse("knowledge:upload", args=[kb.slug]), {"files": list(files)}, **HTMX)


def test_home_lists_knowledge_bases(client, kb):
    response = client.get(reverse("knowledge:home"))
    assert response.status_code == 200
    assert kb.name in response.content.decode()


def test_create_knowledge_base(client):
    response = client.post(reverse("knowledge:create"), {"name": "Support docs", "description": "FAQ"}, **HTMX)
    assert response.status_code == 204
    kb = KnowledgeBase.objects.get(name="Support docs")
    assert response["HX-Redirect"] == kb.get_absolute_url()
    assert kb.slug == "support-docs" and len(kb.public_key) >= 12


def test_create_knowledge_base_requires_name(client):
    response = client.post(reverse("knowledge:create"), {"name": ""}, **HTMX)
    assert response.status_code == 422
    assert not KnowledgeBase.objects.exists()


def test_upload_md_pdf_and_docx_are_ingested(client, kb, django_capture_on_commit_callbacks):
    files = [
        SimpleUploadedFile("faq.md", b"# FAQ\n\nOur support team answers within one business day."),
        SimpleUploadedFile("guide.pdf", make_pdf(["Install the agent first.", "Then configure SSO."])),
        SimpleUploadedFile("policy.docx", make_docx()),
    ]
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, kb, *files)

    assert response.status_code == 200
    assert "Uploaded 3 files" in response.content.decode()
    documents = {d.name: d for d in kb.documents.all()}
    assert set(documents) == {"faq.md", "guide.pdf", "policy.docx"}
    assert all(d.status == Document.Status.READY for d in documents.values()), [d.error for d in documents.values()]
    assert documents["guide.pdf"].page_count == 2
    assert vectorstore.count_chunks(kb.pk) >= 3


def test_upload_page_shows_status_badges(client, kb, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        upload(client, kb, SimpleUploadedFile("notes.txt", b"Plain text notes about the onboarding process."))
    html = client.get(reverse("knowledge:documents", args=[kb.slug]), **HTMX).content.decode()
    assert "notes.txt" in html and "ready" in html.lower()


@pytest.mark.parametrize(
    "upload_file,message",
    [
        (SimpleUploadedFile("malware.exe", b"MZ..."), "unsupported type"),
        (SimpleUploadedFile("fake.pdf", b"not really a pdf"), "does not look like a .pdf"),
        (SimpleUploadedFile("empty.txt", b""), "empty"),
    ],
)
def test_upload_rejects_invalid_files(client, kb, upload_file, message):
    response = upload(client, kb, upload_file)
    assert response.status_code == 422
    assert message.lower() in response.content.decode().lower()
    assert not kb.documents.exists()


@override_settings(MAX_UPLOAD_MB=1)
def test_upload_rejects_large_files(client, kb):
    big = SimpleUploadedFile("big.txt", b"a" * (1024 * 1024 + 1))
    response = upload(client, kb, big)
    assert response.status_code == 422
    assert "larger than 1 MB" in response.content.decode()


def test_upload_requires_a_file(client, kb):
    response = client.post(reverse("knowledge:upload", args=[kb.slug]), {}, **HTMX)
    assert response.status_code == 422
    assert "required" in response.content.decode()


def test_failed_documents_report_their_error(client, kb, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        upload(client, kb, SimpleUploadedFile("blank.md", b"   \n\n  "))
    document = kb.documents.get()
    assert document.status == Document.Status.FAILED
    assert document.error


def test_demo_knowledge_base_is_read_only(client):
    demo = KnowledgeBase.objects.create(name="Demo", is_demo=True)
    response = upload(client, demo, SimpleUploadedFile("x.md", b"# hi\n\nhello there"))
    assert response.status_code == 403
    assert client.post(reverse("knowledge:delete", args=[demo.slug])).status_code == 403
    assert not demo.documents.exists()


@override_settings(UPLOAD_RATE_LIMIT="1/60")
def test_uploads_are_rate_limited_per_ip(client, kb):
    upload(client, kb, SimpleUploadedFile("a.md", b"# A\n\nfirst file"))
    response = upload(client, kb, SimpleUploadedFile("b.md", b"# B\n\nsecond file"))
    assert response.status_code == 429


def test_add_url_crawls_in_background(client, kb, monkeypatch, django_capture_on_commit_callbacks):
    monkeypatch.setattr("apps.knowledge.views.assert_public_url", lambda url: None)
    pages = [Section(text="# Shipping\n\nOrders ship within 2 days.", url="https://shop.example.com/shipping")]
    monkeypatch.setattr("apps.ingestion.services.pipeline.crawl_site", lambda url: pages)

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(reverse("knowledge:add_url", args=[kb.slug]), {"url": "shop.example.com"}, **HTMX)

    assert response.status_code == 200
    document = kb.documents.get()
    assert document.url == "https://shop.example.com"
    assert document.status == Document.Status.READY
    assert document.page_count == 1


def test_add_url_blocks_private_addresses(client, kb):
    response = client.post(reverse("knowledge:add_url", args=[kb.slug]), {"url": "http://127.0.0.1:8000/"}, **HTMX)
    assert response.status_code == 422
    assert not kb.documents.exists()


def test_delete_document_removes_vectors(client, handbook_kb):
    document = handbook_kb.documents.get(name="Vacation policy")
    response = client.post(reverse("knowledge:delete_document", args=[handbook_kb.slug, document.pk]), **HTMX)
    assert response.status_code == 200
    assert not Document.objects.filter(pk=document.pk).exists()
    assert vectorstore.count_chunks(handbook_kb.pk, document.pk) == 0


def test_document_source_serves_file_safely(client, handbook_kb):
    document = handbook_kb.documents.first()
    response = client.get(reverse("knowledge:document_source", args=[handbook_kb.public_key, document.pk]))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert response["Content-Security-Policy"] == "sandbox"
    assert b"".join(response.streaming_content).startswith(b"# ")


def test_chat_page_and_widget(client, kb):
    page = client.get(reverse("chat:chat", args=[kb.slug]))
    assert page.status_code == 200
    assert kb.public_key in page.content.decode()

    script = client.get(reverse("chat:widget_js"))
    assert script.status_code == 200
    assert script["Content-Type"].startswith("application/javascript")
    assert script["Access-Control-Allow-Origin"] == "*"
    body = script.content.decode()
    assert "DocsQAWidget" in body and "DocsQA" in body


def test_widget_demo_page_embeds_script(client, kb):
    response = client.get(reverse("chat:widget_demo") + f"?kb={kb.public_key}")
    assert response.status_code == 200
    html = response.content.decode()
    assert "widget.js" in html and kb.public_key in html


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
