from django.conf import settings
from django.http import HttpRequest


def site(_request: HttpRequest) -> dict[str, object]:
    return {
        "SITE_NAME": settings.SITE_NAME,
        "GITHUB_URL": settings.GITHUB_URL,
        "LLM_PROVIDER": settings.LLM_PROVIDER,
        "PUBLIC_UPLOADS_ENABLED": settings.PUBLIC_UPLOADS_ENABLED,
    }
