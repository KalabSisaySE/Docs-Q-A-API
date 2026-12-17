from __future__ import annotations

import mimetypes
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import (
    FileResponse,
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseForbidden,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.ingestion.services.pipeline import needs_reindex
from apps.ingestion.services.runner import enqueue_ingestion
from apps.ingestion.services.urlsafety import UnsafeURL, assert_public_url
from apps.knowledge.forms import KnowledgeBaseForm, UploadForm, UrlForm
from apps.knowledge.models import Document, KnowledgeBase
from services import ratelimit, vectorstore
from services.net import client_ip_from_request


def _is_htmx(request: HttpRequest) -> bool:
    return request.headers.get("HX-Request") == "true"


def _can_edit(request: HttpRequest, kb: KnowledgeBase) -> bool:
    if request.user.is_staff:
        return True
    return settings.PUBLIC_UPLOADS_ENABLED and not kb.is_demo


def _rate_limited(request: HttpRequest) -> ratelimit.RateLimitResult:
    rule = ratelimit.RateLimit.parse(settings.UPLOAD_RATE_LIMIT)
    return ratelimit.hit("upload", client_ip_from_request(request), rule)


def _documents_response(
    request: HttpRequest,
    kb: KnowledgeBase,
    errors: list[str] | None = None,
    notice: str | None = None,
    status: int = 200,
) -> HttpResponse:
    documents = list(kb.documents.all())
    return render(
        request,
        "knowledge/partials/documents.html",
        {
            "kb": kb,
            "documents": documents,
            "polling": any(d.is_active for d in documents),
            "errors": errors or [],
            "notice": notice,
            "can_edit": _can_edit(request, kb),
        },
        status=status,
    )


@require_GET
def home(request: HttpRequest) -> HttpResponse:
    knowledge_bases = KnowledgeBase.objects.all()
    return render(
        request,
        "knowledge/home.html",
        {"knowledge_bases": knowledge_bases, "form": KnowledgeBaseForm()},
    )


@require_POST
def kb_create(request: HttpRequest) -> HttpResponse:
    if not (settings.PUBLIC_UPLOADS_ENABLED or request.user.is_staff):
        return HttpResponseForbidden("Creating knowledge bases is disabled on this instance.")
    form = KnowledgeBaseForm(request.POST)
    if not form.is_valid():
        return render(request, "knowledge/partials/kb_form.html", {"form": form}, status=422)
    kb = form.save()
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Redirect"] = kb.get_absolute_url()
        return response
    return redirect(kb)


@require_GET
def kb_detail(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    host = request.get_host()
    scheme = "https" if request.is_secure() else "http"
    documents = list(kb.documents.all())
    return render(
        request,
        "knowledge/detail.html",
        {
            "kb": kb,
            "documents": documents,
            "polling": any(d.is_active for d in documents),
            "upload_form": UploadForm(),
            "url_form": UrlForm(),
            "can_edit": _can_edit(request, kb),
            "needs_reindex": needs_reindex(kb),
            "widget_src": f"{scheme}://{host}/widget.js",
            "max_upload_mb": settings.MAX_UPLOAD_MB,
            "crawl_max_pages": settings.CRAWL_MAX_PAGES,
        },
    )


@require_POST
def kb_delete(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not _can_edit(request, kb):
        return HttpResponseForbidden("This knowledge base is read-only.")
    vectorstore.delete_knowledge_base(kb.pk)
    for document in kb.documents.exclude(file=""):
        document.file.delete(save=False)
    kb.delete()
    messages.success(request, f"Deleted “{kb.name}”.")
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Redirect"] = "/"
        return response
    return redirect("knowledge:home")


@require_GET
def documents_partial(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    return _documents_response(request, kb)


@require_POST
def upload_documents(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not _can_edit(request, kb):
        return _documents_response(request, kb, ["This knowledge base is read-only."], status=403)
    limit = _rate_limited(request)
    if not limit.allowed:
        message = f"Too many uploads. Try again in {limit.retry_after} seconds."
        return _documents_response(request, kb, [message], status=429)

    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        errors = [e for field_errors in form.errors.values() for e in field_errors]
        return _documents_response(request, kb, errors, status=422)

    created = []
    with transaction.atomic():
        for upload in form.cleaned_data["files"]:
            document = Document.objects.create(
                knowledge_base=kb,
                name=upload.name[:255],
                source_type=Document.SourceType.FILE,
                file=upload,
            )
            created.append(document)
            enqueue_ingestion(document.pk)
    noun = "file" if len(created) == 1 else "files"
    return _documents_response(request, kb, notice=f"Uploaded {len(created)} {noun}. Indexing started.")


@require_POST
def add_url(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not _can_edit(request, kb):
        return _documents_response(request, kb, ["This knowledge base is read-only."], status=403)
    limit = _rate_limited(request)
    if not limit.allowed:
        message = f"Too many requests. Try again in {limit.retry_after} seconds."
        return _documents_response(request, kb, [message], status=429)

    form = UrlForm(request.POST)
    if not form.is_valid():
        errors = [e for field_errors in form.errors.values() for e in field_errors]
        return _documents_response(request, kb, errors, status=422)
    url = form.cleaned_data["url"]
    try:
        assert_public_url(url)
    except UnsafeURL as exc:
        return _documents_response(request, kb, [str(exc)], status=422)

    with transaction.atomic():
        document = Document.objects.create(
            knowledge_base=kb,
            name=urlsplit(url).netloc + (urlsplit(url).path.rstrip("/") or ""),
            source_type=Document.SourceType.URL,
            url=url,
        )
        enqueue_ingestion(document.pk)
    return _documents_response(
        request, kb, notice=f"Crawling up to {settings.CRAWL_MAX_PAGES} pages from {urlsplit(url).netloc}."
    )


@require_POST
def delete_document(request: HttpRequest, slug: str, document_id: int) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not _can_edit(request, kb):
        return _documents_response(request, kb, ["This knowledge base is read-only."], status=403)
    document = get_object_or_404(Document, pk=document_id, knowledge_base=kb)
    vectorstore.delete_document_chunks(kb.pk, document.pk)
    if document.file:
        document.file.delete(save=False)
    document.delete()
    return _documents_response(request, kb, notice=f"Removed {document.name}.")


@require_POST
def retry_document(request: HttpRequest, slug: str, document_id: int) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not _can_edit(request, kb):
        return _documents_response(request, kb, ["This knowledge base is read-only."], status=403)
    document = get_object_or_404(Document, pk=document_id, knowledge_base=kb)
    Document.objects.filter(pk=document.pk).update(status=Document.Status.PENDING, error="")
    enqueue_ingestion(document.pk)
    return _documents_response(request, kb, notice=f"Re-indexing {document.name}.")


@require_POST
def reindex(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    if not (_can_edit(request, kb) or needs_reindex(kb)):
        return HttpResponseForbidden("This knowledge base is read-only.")
    ids = list(kb.documents.values_list("pk", flat=True))
    # Drop every collection for this KB (including ones from an older embedding model).
    vectorstore.delete_knowledge_base(kb.pk)
    kb.documents.update(status=Document.Status.PENDING, error="")
    for document_id in ids:
        enqueue_ingestion(document_id)
    return _documents_response(request, kb, notice=f"Re-indexing {len(ids)} documents.")


@require_GET
def document_source(request: HttpRequest, public_key: str, document_id: int) -> HttpResponse:
    """Opens the original file behind a citation (PDFs jump to the cited page via #page=N)."""
    kb = get_object_or_404(KnowledgeBase, public_key=public_key)
    document = get_object_or_404(Document, pk=document_id, knowledge_base=kb)
    if document.source_type == Document.SourceType.URL:
        return redirect(document.url)
    if not document.file:
        raise Http404("No file for this document.")
    extension = document.extension
    content_type = {
        ".md": "text/plain; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".pdf": "application/pdf",
    }.get(extension) or (mimetypes.guess_type(document.name)[0] or "application/octet-stream")
    response = FileResponse(
        document.file.open("rb"),
        content_type=content_type,
        as_attachment=extension == ".docx",
        filename=document.name,
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response
