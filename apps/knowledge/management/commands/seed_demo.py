"""Create (or refresh) the read-only demo knowledge base from demo_data/fernway."""

from __future__ import annotations

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from apps.ingestion.services.pipeline import ingest_document
from apps.knowledge.models import Document, KnowledgeBase
from services import vectorstore
from services.llm import embedding_signature

DEMO_NAME = "Fernway Help Center"
DEMO_DESCRIPTION = (
    "Help center of Fernway, a fictional appointment-scheduling app: plans and billing, "
    "integrations, account security, teams, the API and troubleshooting."
)


class Command(BaseCommand):
    help = "Seed the demo knowledge base (idempotent). Use --force to rebuild it."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--force", action="store_true", help="Delete and re-ingest the demo KB.")

    def handle(self, *args, force: bool = False, **options) -> None:
        files = sorted(settings.DEMO_DATA_DIR.glob("*.md"))
        if not files:
            self.stderr.write(self.style.ERROR(f"No demo files in {settings.DEMO_DATA_DIR}"))
            return

        kb = KnowledgeBase.objects.filter(slug=settings.DEMO_KB_SLUG).first()
        if kb and not force and self._is_current(kb, len(files)):
            self.stdout.write(self.style.SUCCESS(f"Demo KB is up to date ({vectorstore.count_chunks(kb.pk)} chunks)."))
            return

        if kb:
            vectorstore.delete_knowledge_base(kb.pk)
            for document in kb.documents.all():
                document.file.delete(save=False)
            kb.documents.all().delete()
        else:
            kb = KnowledgeBase(slug=settings.DEMO_KB_SLUG)
        kb.name = DEMO_NAME
        kb.description = DEMO_DESCRIPTION
        kb.public_key = settings.DEMO_PUBLIC_KEY
        kb.is_demo = True
        kb.save()

        failures = 0
        for path in files:
            with path.open("rb") as handle:
                document = Document.objects.create(
                    knowledge_base=kb,
                    name=_title(path),
                    source_type=Document.SourceType.FILE,
                    file=File(handle, name=path.name),
                )
            result = ingest_document(document.pk)
            if result is None or result.status != Document.Status.READY:
                failures += 1
                error = result.error if result else "missing"
                self.stderr.write(self.style.WARNING(f"  {path.name}: failed ({error})"))
            else:
                self.stdout.write(f"  {path.name}: {result.chunk_count} chunks")

        style = self.style.WARNING if failures else self.style.SUCCESS
        self.stdout.write(style(f"Seeded '{kb.name}' with {len(files) - failures}/{len(files)} documents."))

    @staticmethod
    def _is_current(kb: KnowledgeBase, expected_files: int) -> bool:
        ready = kb.documents.filter(status=Document.Status.READY).count()
        return (
            ready == expected_files
            and kb.index_signature == embedding_signature()
            and vectorstore.count_chunks(kb.pk) > 0
        )


def _title(path) -> str:
    """Use the Markdown H1 as the display name ("Plans and pricing")."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem.replace("-", " ").title()
