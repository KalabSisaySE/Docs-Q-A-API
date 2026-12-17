from django.core.management.base import BaseCommand

from apps.ingestion.services.pipeline import ingest_document
from apps.knowledge.models import Document


class Command(BaseCommand):
    help = "Finish documents left pending/processing by a restart (runs inline)."

    def handle(self, *args, **options) -> None:
        unfinished = Document.objects.filter(status__in=[Document.Status.PENDING, Document.Status.PROCESSING])
        count = 0
        for document_id in unfinished.values_list("pk", flat=True):
            ingest_document(document_id)
            count += 1
        self.stdout.write(f"Resumed {count} document(s).")
