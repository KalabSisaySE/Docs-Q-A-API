"""Guards against server-side request forgery when crawling user-supplied URLs.

A public demo that fetches arbitrary URLs must not be usable to reach the host's
private network or cloud metadata endpoints, so every hop (including redirects)
must resolve only to public IP addresses.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    pass


def resolve_host(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURL(f"Could not resolve {host}") from exc
    return sorted({info[4][0] for info in infos})


def assert_public_url(url: str, resolver=resolve_host) -> None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise UnsafeURL("Only http and https URLs are supported.")
    host = parts.hostname
    if not host:
        raise UnsafeURL("The URL has no host.")
    if parts.username or parts.password:
        raise UnsafeURL("URLs with credentials are not allowed.")
    for address in resolver(host):
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:
            raise UnsafeURL(f"{host} resolves to a non-public address.")
