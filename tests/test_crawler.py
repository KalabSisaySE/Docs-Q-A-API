import pytest

from apps.ingestion.services.crawler import CrawlError, FetchResult, crawl_site, extract_page, normalize_url
from apps.ingestion.services.urlsafety import UnsafeURL, assert_public_url


def page(title: str, body: str, links: list[str] = ()) -> str:
    anchors = "".join(f'<a href="{href}">link</a>' for href in links)
    return (
        f"<html><head><title>{title}</title><script>var x = 1;</script></head><body>"
        f"<nav>Home Products About</nav><main><h1>{title}</h1><p>{body}</p>{anchors}</main>"
        f"<footer>Copyright footer text</footer></body></html>"
    )


SITE = {
    "https://docs.example.com/": page(
        "Docs home",
        "Welcome to the documentation for our product. Start with the guides below to learn the basics.",
        ["/guide", "/pricing#plans", "https://other.example.org/ad", "/logo.png", "mailto:hi@example.com"],
    ),
    "https://docs.example.com/guide": page(
        "Guide", "The setup guide explains installation, configuration and your first project in detail.", ["/"]
    ),
    "https://docs.example.com/pricing": page(
        "Pricing", "The Pro plan costs 10 dollars per month and includes unlimited projects for your team.", []
    ),
    "https://docs.example.com/robots.txt": "User-agent: *\nDisallow: /private\n",
}


def fake_fetch(url: str) -> FetchResult:
    if url not in SITE:
        return FetchResult(url, 404, "text/html", "")
    content_type = "text/plain" if url.endswith("robots.txt") else "text/html"
    return FetchResult(url, 200, content_type, SITE[url])


def test_crawl_stays_on_domain_and_extracts_main_text():
    sections = crawl_site("https://docs.example.com", fetch=fake_fetch)

    urls = [s.url for s in sections]
    assert urls == [
        "https://docs.example.com/",
        "https://docs.example.com/guide",
        "https://docs.example.com/pricing",
    ]
    pricing = sections[-1]
    assert pricing.title == "Pricing"
    assert "Pro plan costs 10 dollars" in pricing.text
    assert "Copyright footer" not in pricing.text
    assert "var x" not in pricing.text


def test_crawl_respects_max_pages():
    sections = crawl_site("https://docs.example.com/", max_pages=2, fetch=fake_fetch)
    assert len(sections) == 2


def test_crawl_respects_robots_txt():
    SITE["https://docs.example.com/"] = page("Docs home", "Welcome to the documentation. " * 3, ["/private/x"])
    SITE["https://docs.example.com/private/x"] = page("Secret", "This private page must never be crawled. " * 3)
    try:
        urls = [s.url for s in crawl_site("https://docs.example.com/", fetch=fake_fetch)]
        assert "https://docs.example.com/private/x" not in urls
    finally:
        SITE["https://docs.example.com/"] = page(
            "Docs home",
            "Welcome to the documentation for our product. Start with the guides below to learn the basics.",
            ["/guide", "/pricing#plans", "https://other.example.org/ad", "/logo.png", "mailto:hi@example.com"],
        )


def test_crawl_raises_when_start_page_fails():
    with pytest.raises(CrawlError):
        crawl_site("https://docs.example.com/missing", fetch=fake_fetch)


def test_extract_page_returns_absolute_links():
    title, text, links = extract_page(page("T", "Body text", ["/a", "b"]), "https://x.com/dir/")
    assert title == "T"
    assert "# T" in text
    assert "https://x.com/a" in links and "https://x.com/dir/b" in links


def test_normalize_url_drops_fragment():
    assert normalize_url("HTTPS://Example.com#top") == "https://example.com/"


@pytest.mark.parametrize(
    "url,addresses",
    [
        ("http://localhost:8000/", ["127.0.0.1"]),
        ("http://internal.corp/", ["10.0.0.5"]),
        ("http://metadata.example/", ["169.254.169.254"]),
        ("ftp://example.com/", ["93.184.216.34"]),
        ("http://user:pw@example.com/", ["93.184.216.34"]),
    ],
)
def test_ssrf_guard_rejects_private_targets(url, addresses):
    with pytest.raises(UnsafeURL):
        assert_public_url(url, resolver=lambda host: addresses)


def test_ssrf_guard_allows_public_hosts():
    assert_public_url("https://example.com/docs", resolver=lambda host: ["93.184.216.34"])
