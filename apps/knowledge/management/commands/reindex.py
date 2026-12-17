"""Re-embed knowledge bases, e.g. after switching from offline mode to Gemini."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.ingestion.services.pipeline import ingest_document, needs_reindex
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore


class Command(BaseCommand):
    help = "Re-index documents. By default only KBs indexed with a different embedding model."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--kb", help="Slug of a single knowledge base to re-index.")
        parser.add_argument("--all", action="store_true", help="Re-index every knowledge base.")

    def handle(self, *args, kb: str | None = None, all: bool = False, **options) -> None:  # noqa: A002
        queryset = KnowledgeBase.objects.all()
        if kb:
            queryset = queryset.filter(slug=kb)
            if not queryset.exists():
                raise CommandError(f"No knowledge base with slug {kb!r}")
        targets = [k for k in queryset if kb or all or needs_reindex(k)]
        if not targets:
            self.stdout.write("Nothing to re-index.")
            return
        for knowledge_base in targets:
            vectorstore.delete_knowledge_base(knowledge_base.pk)
            ok = 0
            for document in knowledge_base.documents.all():
                result = ingest_document(document.pk)
                ok += bool(result and result.status == Document.Status.READY)
            self.stdout.write(f"{knowledge_base.name}: {ok}/{knowledge_base.documents.count()} documents ready")
