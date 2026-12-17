"""Same-domain breadth-first website crawler.

Fetches up to `max_pages` HTML pages on the start URL's host, honours robots.txt,
strips navigation/boilerplate and returns one Section per page with its URL so
answers can cite the exact page.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from urllib import robotparser
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from apps.ingestion.services.cleaning import clean_text
from apps.ingestion.services.types import Section
from apps.ingestion.services.urlsafety import UnsafeURL, assert_public_url

logger = logging.getLogger(__name__)

USER_AGENT = "DocsQA-Crawler/1.0 (+https://github.com/KalabSisaySE/Docs-Q-A-API)"
BOILERPLATE_TAGS = ["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe"]
SKIPPED_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".json", ".xml",
    ".zip", ".gz", ".mp3", ".mp4", ".avi", ".mov", ".woff", ".woff2", ".ttf", ".pdf", ".docx",
)  # fmt: skip
MAX_RESPONSE_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5


@dataclass(frozen=True)
class FetchResult:
    url: str
    status: int
    content_type: str
    text: str


Fetcher = Callable[[str], FetchResult]


class CrawlError(RuntimeError):
    pass


def normalize_url(url: str) -> str:
    url, _ = urldefrag(url.strip())
    parts = urlsplit(url)
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def same_site(url: str, root_host: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    root = root_host.lower()
    return host == root or host.removeprefix("www.") == root.removeprefix("www.")


def http_fetch(url: str) -> FetchResult:
    """GET with redirects followed manually so every hop is SSRF-checked."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        assert_public_url(current)
        response = requests.get(
            current,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            timeout=settings.CRAWL_TIMEOUT_SECONDS,
            allow_redirects=False,
            stream=True,
        )
        if response.is_redirect and response.headers.get("location"):
            current = urljoin(current, response.headers["location"])
            response.close()
            continue
        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        body = b""
        if content_type in {"text/html", "application/xhtml+xml", "text/plain"}:
            for block in response.iter_content(64 * 1024):
                body += block
                if len(body) > MAX_RESPONSE_BYTES:
                    break
        response.close()
        encoding = response.encoding or "utf-8"
        return FetchResult(current, response.status_code, content_type, body.decode(encoding, errors="replace"))
    raise CrawlError(f"Too many redirects for {url}")


def extract_page(html: str, base_url: str) -> tuple[str, str, list[str]]:
    """Return (title, main text, absolute links) for an HTML page."""
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    links = [urljoin(base_url, a["href"]) for a in soup.find_all("a", href=True)]
    for tag in soup(BOILERPLATE_TAGS):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.find(attrs={"role": "main"}) or soup.body or soup
    for heading in main.find_all(["h1", "h2", "h3", "h4"]):
        level = int(heading.name[1])
        heading.replace_with(f"\n{'#' * level} {heading.get_text(' ', strip=True)}\n")
    text = clean_text(main.get_text("\n"))
    return title or base_url, text, links


def load_robots(start_url: str, fetch: Fetcher) -> robotparser.RobotFileParser | None:
    parts = urlsplit(start_url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = robotparser.RobotFileParser()
    try:
        result = fetch(robots_url)
    except (requests.RequestException, UnsafeURL, CrawlError):
        return None
    if result.status >= 400:
        return None
    parser.parse(result.text.splitlines())
    return parser


def crawl_site(
    start_url: str,
    max_pages: int | None = None,
    fetch: Fetcher = http_fetch,
    respect_robots: bool = True,
) -> list[Section]:
    max_pages = max_pages or settings.CRAWL_MAX_PAGES
    start = normalize_url(start_url)
    root_host = urlsplit(start).hostname or ""
    robots = load_robots(start, fetch) if respect_robots else None

    queue: deque[str] = deque([start])
    seen: set[str] = {start}
    sections: list[Section] = []
    errors = 0

    while queue and len(sections) < max_pages:
        url = queue.popleft()
        if robots is not None and not robots.can_fetch(USER_AGENT, url):
            continue
        try:
            result = fetch(url)
        except UnsafeURL:
            if url == start:
                raise
            continue
        except (requests.RequestException, CrawlError) as exc:
            errors += 1
            logger.info("Crawl fetch failed for %s: %s", url, exc)
            if url == start:
                raise CrawlError(f"Could not fetch {url}: {exc}") from exc
            continue

        if result.status >= 400 or result.content_type not in {"text/html", "application/xhtml+xml"}:
            if url == start and result.status >= 400:
                raise CrawlError(f"{url} returned HTTP {result.status}")
            continue
        if not same_site(result.url, root_host):
            continue  # redirected off-site

        title, text, links = extract_page(result.text, result.url)
        if len(text) >= 50:
            sections.append(Section(text=f"# {title}\n\n{text}", url=result.url, title=title))

        for link in links:
            candidate = normalize_url(link)
            if (
                candidate not in seen
                and urlsplit(candidate).scheme in {"http", "https"}
                and same_site(candidate, root_host)
                and not urlsplit(candidate).path.lower().endswith(SKIPPED_EXTENSIONS)
            ):
                seen.add(candidate)
                queue.append(candidate)

    if not sections:
        raise CrawlError("No readable pages were found at that URL.")
    logger.info("Crawled %s pages from %s (%s fetch errors)", len(sections), start, errors)
    return sections
