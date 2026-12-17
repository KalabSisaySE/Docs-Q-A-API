from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest, JsonResponse
from django.urls import include, path
from django.views.static import serve


def healthz(_request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok", "llm_provider": settings.LLM_PROVIDER})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz", healthz, name="healthz"),
    path("", include("apps.chat.urls")),
    path("", include("apps.knowledge.urls")),
]

if settings.DEBUG:
    urlpatterns += [path("media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT})]
