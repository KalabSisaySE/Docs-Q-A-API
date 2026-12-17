from django.contrib import admin

from apps.knowledge.models import Document, KnowledgeBase


class DocumentInline(admin.TabularInline):
    model = Document
    extra = 0
    fields = ("name", "source_type", "status", "chunk_count", "page_count", "error")
    readonly_fields = fields
    can_delete = False
    show_change_link = True


@admin.register(KnowledgeBase)
class KnowledgeBaseAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_demo", "index_signature", "created_at")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("public_key", "index_signature")
    inlines = [DocumentInline]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("name", "knowledge_base", "source_type", "status", "chunk_count", "updated_at")
    list_filter = ("status", "source_type", "knowledge_base")
    search_fields = ("name", "url")
