"""Unit tests for the HTML -> Markdown extractor."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Make ``src`` importable when pytest is launched from any directory.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.extractor import (  # noqa: E402
    DEFAULT_MAX_CHARS,
    MAX_LINKS,
    build_error_record,
    extract_from_html,
    utc_now_iso,
)

FULL_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Fallback | Site</title>
  <meta property="og:title" content="Open Graph Title">
  <meta name="description" content="A page about clean markdown.">
  <meta name="author" content="Jane Doe">
  <meta property="article:published_time" content="2026-01-15T08:30:00Z">
  <meta property="og:image" content="/images/og.png">
  <style>.style-boilerplate { color: red; }</style>
  <script>window.demoValue = "SHOULD_NOT_APPEAR";</script>
</head>
<body>
  <header>
    <nav><a href="/nav-home">Home</a> <a href="/about">About</a></nav>
  </header>
  <main>
    <article>
      <h1>Main Heading</h1>
      <p>Hello <strong>world</strong>, read the <a href="docs/getting-started">docs</a> and see <a href="/pricing">pricing</a>.</p>
      <p><img src="/img/diagram.png" alt="Diagram"></p>
      <p><a href="#section">Jump link</a> <a href="mailto:test@example.com">Email</a> <a href="javascript:void(0)">JS</a></p>
      <script>console.log("SHOULD_NOT_APPEAR_2")</script>
      <style>.inline-style-boilerplate { display: none; }</style>
      <ul>
        <li>First item</li>
        <li>Second item</li>
      </ul>
    </article>
  </main>
  <footer>Footer boilerplate text <a href="/privacy">Privacy</a></footer>
</body>
</html>
"""

FULL_URL = "https://example.com/blog/post"


def test_html_to_clean_markdown_and_boilerplate_removal():
    record = extract_from_html(FULL_HTML, FULL_URL, extracted_at="2026-12-27T00:00:00Z")

    md = record["markdown"]
    assert md.startswith("# Main Heading")
    assert "Hello **world**" in md
    assert "[docs](https://example.com/blog/docs/getting-started)" in md
    assert "[pricing](https://example.com/pricing)" in md
    assert "![Diagram](https://example.com/img/diagram.png)" in md
    assert "- First item" in md
    assert "- Second item" in md

    # Boilerplate must be gone from Markdown.
    for unwanted in [
        "SHOULD_NOT_APPEAR",
        "SHOULD_NOT_APPEAR_2",
        "style-boilerplate",
        "inline-style-boilerplate",
        "Footer boilerplate text",
        "Privacy",
        "Home",
        "About",
        "nav-home",
    ]:
        assert unwanted not in md, f"boilerplate leaked into markdown: {unwanted}"

    # No excessive blank lines.
    assert "\n\n\n" not in md


def test_metadata_extraction_open_graph_and_meta():
    record = extract_from_html(FULL_HTML, FULL_URL, extracted_at="2026-12-27T00:00:00Z")

    assert record["url"] == FULL_URL
    assert record["finalUrl"] == FULL_URL
    assert record["title"] == "Open Graph Title"
    assert record["description"] == "A page about clean markdown."
    assert record["author"] == "Jane Doe"
    assert record["publishedDate"] == "2026-01-15T08:30:00Z"
    assert record["language"] == "en"
    assert record["ogImage"] == "https://example.com/images/og.png"
    assert record["statusCode"] == 200
    assert record["extractedAt"] == "2026-12-27T00:00:00Z"
    assert record["wordCount"] > 0
    assert "error" not in record


def test_links_are_absolute_deduplicated_and_from_main_content_only():
    record = extract_from_html(FULL_HTML, FULL_URL)

    assert record["links"] == [
        {
            "text": "docs",
            "url": "https://example.com/blog/docs/getting-started",
        },
        {
            "text": "pricing",
            "url": "https://example.com/pricing",
        },
    ]

    duplicate_html = """
    <html><body><main>
      <a href="/same">Same</a>
      <a href="/same">Same again</a>
      <a href="https://other.example/b">Other</a>
    </main></body></html>
    """
    record = extract_from_html(duplicate_html, "https://example.com/page")
    assert [link["url"] for link in record["links"]] == [
        "https://example.com/same",
        "https://other.example/b",
    ]
    assert record["links"][0]["text"] == "Same"


def test_links_cap_is_enforced():
    anchors = "".join(f'<a href="/p/{i}">Page {i}</a>' for i in range(MAX_LINKS + 25))
    record = extract_from_html(f"<html><body><main>{anchors}</main></body></html>", "https://example.com/")
    assert len(record["links"]) == MAX_LINKS


def test_relative_links_and_images_respect_base_href():
    html = """
    <html>
      <head><base href="https://cdn.example.org/base/"></head>
      <body><main>
        <p>See <a href="guide.html">guide</a> and <img src="pic.png" alt="Pic"></p>
      </main></body>
    </html>
    """
    record = extract_from_html(html, "https://site.example/page")

    assert "[guide](https://cdn.example.org/base/guide.html)" in record["markdown"]
    assert "![Pic](https://cdn.example.org/base/pic.png)" in record["markdown"]
    assert record["links"] == [
        {"text": "guide", "url": "https://cdn.example.org/base/guide.html"}
    ]


def test_lazy_loaded_image_uses_data_src():
    html = """
    <html><body><article>
      <p><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" data-src="/lazy/photo.jpg" alt="Lazy"></p>
    </article></body></html>
    """
    record = extract_from_html(html, "https://example.com/post")
    assert "![Lazy](https://example.com/lazy/photo.jpg)" in record["markdown"]


def test_truncation_respects_max_chars():
    long_html = "<html><body><main><p>" + " ".join(f"word{i}" for i in range(300)) + "</p></main></body></html>"

    record = extract_from_html(long_html, "https://example.com/long", max_chars=50)
    assert len(record["markdown"]) <= 50
    assert record["markdown"]

    record = extract_from_html(long_html, "https://example.com/long", max_chars=120)
    assert len(record["markdown"]) <= 120
    assert record["markdown"]
    assert not record["markdown"].endswith(" ")

    # Truncated word count should reflect the returned (shorter) Markdown.
    full = extract_from_html(long_html, "https://example.com/long", max_chars=DEFAULT_MAX_CHARS)
    assert record["wordCount"] < full["wordCount"]


def test_include_links_false_omits_links_field():
    record = extract_from_html(FULL_HTML, FULL_URL, include_links=False)
    assert "links" not in record
    assert record["markdown"].startswith("# Main Heading")


def test_include_metadata_false_nulls_metadata_fields():
    record = extract_from_html(FULL_HTML, FULL_URL, include_metadata=False)
    for key in ("title", "description", "author", "publishedDate", "language", "ogImage"):
        assert record[key] is None
    assert record["markdown"].startswith("# Main Heading")


def test_json_ld_metadata_fallbacks_and_script_removal():
    data = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": "LD Title",
        "description": "LD description",
        "author": {"@type": "Person", "name": "Kim Minji"},
        "datePublished": "2026-02-03T10:00:00+09:00",
        "image": {"url": "/ld-image.jpg"},
    }
    html = f"""
    <html lang="ko">
      <head>
        <script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>
      </head>
      <body>
        <article><p>본문 내용입니다.</p></article>
      </body>
    </html>
    """
    record = extract_from_html(html, "https://news.example.com/a/1")

    assert record["title"] == "LD Title"
    assert record["description"] == "LD description"
    assert record["author"] == "Kim Minji"
    assert record["publishedDate"] == "2026-02-03T10:00:00+09:00"
    assert record["ogImage"] == "https://news.example.com/ld-image.jpg"
    assert record["language"] == "ko"
    assert "본문 내용입니다." in record["markdown"]
    assert "schema.org" not in record["markdown"]


def test_malformed_json_ld_is_ignored_safely():
    html = """
    <html><head><script type="application/ld+json">{not valid json</script></head>
    <body><main><p>Still extracted.</p></main></body></html>
    """
    record = extract_from_html(html, "https://example.com/bad-json")
    assert "Still extracted." in record["markdown"]
    assert record["title"] is None


def test_title_and_date_fallbacks_from_title_tag_h1_and_time():
    html = """
    <html><body><article>
      <h1>H1 Title</h1>
      <time datetime="2025-12-01">December 1, 2025</time>
      <p>Some article body.</p>
    </article></body></html>
    """
    record = extract_from_html(html, "https://example.com/article")
    assert record["title"] == "H1 Title"
    assert record["publishedDate"] == "2025-12-01"
    assert record["language"] is None
    assert record["ogImage"] is None

    title_html = "<html><head><title>  Fallback   Title  </title></head><body><p>Body</p></body></html>"
    record = extract_from_html(title_html, "https://example.com/")
    assert record["title"] == "Fallback Title"


def test_main_content_selection_skips_sidebar():
    html = """
    <html><body>
      <div class="sidebar">Sidebar junk that should not be included.</div>
      <main><article><p>Real story content here.</p></article></main>
    </body></html>
    """
    record = extract_from_html(html, "https://example.com/story")
    assert "Real story content here." in record["markdown"]
    assert "Sidebar junk" not in record["markdown"]


def test_word_count_for_simple_paragraph():
    html = "<html><body><main><p>One two three four</p></main></body></html>"
    record = extract_from_html(html, "https://example.com/")
    assert record["wordCount"] == 4
    assert record["markdown"] == "One two three four"


def test_empty_html_does_not_crash():
    record = extract_from_html("", "https://example.com/empty")
    assert record["markdown"] == ""
    assert record["wordCount"] == 0
    assert record["links"] == []


def test_build_error_record_shape():
    record = build_error_record(
        "https://example.com/missing",
        "HTTP 404 Not Found",
        status_code=404,
        final_url="https://example.com/missing",
        extracted_at="2026-01-01T00:00:00Z",
    )
    assert record["url"] == "https://example.com/missing"
    assert record["finalUrl"] == "https://example.com/missing"
    assert record["markdown"] == ""
    assert record["wordCount"] == 0
    assert record["statusCode"] == 404
    assert record["extractedAt"] == "2026-01-01T00:00:00Z"
    assert record["error"] == "HTTP 404 Not Found"
    assert record["title"] is None


def test_utc_now_iso_format():
    value = utc_now_iso()
    assert value.endswith("Z")
    assert "T" in value
