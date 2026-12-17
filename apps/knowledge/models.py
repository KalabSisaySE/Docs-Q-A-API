from __future__ import annotations

import secrets
from pathlib import Path

from django.db import models
from django.urls import reverse
from django.utils.text import slugify


def generate_public_key() -> str:
    return secrets.token_urlsafe(12)


class KnowledgeBase(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    public_key = models.CharField(
        max_length=64,
        unique=True,
        default=generate_public_key,
        help_text="Identifies the KB to the chat socket and the embeddable widget.",
    )
    allowed_origins = models.TextField(
        blank=True,
        help_text="Comma-separated origins allowed to embed the widget "
        "(e.g. https://example.com). Leave empty to allow any site.",
    )
    is_demo = models.BooleanField(default=False, help_text="Demo KBs are read-only in the UI.")
    index_signature = models.CharField(
        max_length=120,
        blank=True,
        help_text="Embedding space the documents were last indexed with.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_demo", "-created_at"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = self._unique_slug()
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("knowledge:detail", args=[self.slug])

    def _unique_slug(self) -> str:
        base = slugify(self.name)[:120] or "knowledge-base"
        slug, n = base, 2
        while KnowledgeBase.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    @property
    def origin_allowlist(self) -> list[str]:
        return [o.strip().rstrip("/").lower() for o in self.allowed_origins.split(",") if o.strip()]

    def origin_allowed(self, origin: str) -> bool:
        allowlist = self.origin_allowlist
        return not allowlist or origin.rstrip("/").lower() in allowlist


def upload_path(instance: Document, filename: str) -> str:
    return f"kb_{instance.knowledge_base_id}/{secrets.token_hex(4)}_{Path(filename).name}"


class Document(models.Model):
    class SourceType(models.TextChoices):
        FILE = "file", "File"
        URL = "url", "Website"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    knowledge_base = models.ForeignKey(KnowledgeBase, on_delete=models.CASCADE, related_name="documents")
    name = models.CharField(max_length=255)
    source_type = models.CharField(max_length=10, choices=SourceType.choices)
    file = models.FileField(upload_to=upload_path, blank=True)
    url = models.URLField(max_length=1000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    page_count = models.PositiveIntegerField(default=0, help_text="PDF pages or crawled web pages.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_active(self) -> bool:
        return self.status in {self.Status.PENDING, self.Status.PROCESSING}

    @property
    def extension(self) -> str:
        return Path(self.file.name).suffix.lower() if self.file else ""
