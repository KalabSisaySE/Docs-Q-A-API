from __future__ import annotations

from functools import lru_cache

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from apps.ingestion.services.pipeline import needs_reindex
from apps.knowledge.models import KnowledgeBase

WIDGET_SOURCES = ("client.js", "widget.js")

DEMO_SUGGESTIONS = [
    "How much does the Team plan cost?",
    "How do I connect Google Calendar?",
    "Can I get a refund if I cancel?",
    "How do I set up two-factor authentication?",
]


@lru_cache(maxsize=1)
def _widget_bundle_cached() -> str:
    return _widget_bundle()


def _widget_bundle() -> str:
    folder = settings.BASE_DIR / "static" / "docsqa"
    parts = [(folder / name).read_text(encoding="utf-8") for name in WIDGET_SOURCES]
    return "/* DocsQA widget */\n" + "\n;\n".join(parts)


@require_GET
def widget_js(_request: HttpRequest) -> HttpResponse:
    """One self-contained script tag: the shared client plus the widget UI."""
    body = _widget_bundle() if settings.DEBUG else _widget_bundle_cached()
    response = HttpResponse(body, content_type="application/javascript; charset=utf-8")
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "public, max-age=300"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_GET
def chat_page(request: HttpRequest, slug: str) -> HttpResponse:
    kb = get_object_or_404(KnowledgeBase, slug=slug)
    return render(
        request,
        "chat/chat.html",
        {
            "kb": kb,
            "suggestions": DEMO_SUGGESTIONS if kb.is_demo else [],
            "document_count": kb.documents.filter(status="ready").count(),
            "needs_reindex": needs_reindex(kb),
        },
    )


@require_GET
def widget_demo(request: HttpRequest) -> HttpResponse:
    """A fictional company's landing page with the widget embedded."""
    kb = KnowledgeBase.objects.filter(is_demo=True).first()
    public_key = request.GET.get("kb") or (kb.public_key if kb else settings.DEMO_PUBLIC_KEY)
    return render(request, "chat/widget_demo.html", {"public_key": public_key})
