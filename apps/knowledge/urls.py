from django.urls import path

from apps.knowledge import views

app_name = "knowledge"

urlpatterns = [
    path("", views.home, name="home"),
    path("kb/new/", views.kb_create, name="create"),
    path("kb/<slug:slug>/", views.kb_detail, name="detail"),
    path("kb/<slug:slug>/delete/", views.kb_delete, name="delete"),
    path("kb/<slug:slug>/documents/", views.documents_partial, name="documents"),
    path("kb/<slug:slug>/upload/", views.upload_documents, name="upload"),
    path("kb/<slug:slug>/add-url/", views.add_url, name="add_url"),
    path("kb/<slug:slug>/reindex/", views.reindex, name="reindex"),
    path("kb/<slug:slug>/documents/<int:document_id>/delete/", views.delete_document, name="delete_document"),
    path("kb/<slug:slug>/documents/<int:document_id>/retry/", views.retry_document, name="retry_document"),
    path("source/<str:public_key>/<int:document_id>/", views.document_source, name="document_source"),
]
