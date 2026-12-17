"""Request metadata helpers shared by HTTP views and the WebSocket consumer."""

from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from django.http import HttpRequest


def _first_forwarded(value: str) -> str | None:
    first = value.split(",")[0].strip()
    return first or None


def client_ip_from_request(request: HttpRequest) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded and (ip := _first_forwarded(forwarded)):
            return ip
    return request.META.get("REMOTE_ADDR") or "unknown"


def header_from_scope(scope: dict, name: str) -> str:
    wanted = name.lower().encode()
    headers: Iterable[tuple[bytes, bytes]] = scope.get("headers", [])
    for key, value in headers:
        if key.lower() == wanted:
            return value.decode("latin-1")
    return ""


def client_ip_from_scope(scope: dict) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = header_from_scope(scope, "x-forwarded-for")
        if forwarded and (ip := _first_forwarded(forwarded)):
            return ip
    client = scope.get("client")
    return client[0] if client else "unknown"
