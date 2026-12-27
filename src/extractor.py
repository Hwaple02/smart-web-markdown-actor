"""Pure-Python HTML to clean Markdown, metadata, and links extractor.

This module has no Apify or network dependencies so it can be unit-tested
in isolation and reused by the Actor entry point.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Comment, Tag
from markdownify import markdownify as markdownify_html

DEFAULT_MAX_CHARS = 20_000
MAX_LINKS = 200

# Tags that are never part of the readable main content.
BOILERPLATE_TAGS = (
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "canvas",
    "iframe",
    "form",
    "button",
    "nav",
    "footer",
    "aside",
)

BOILERPLATE_SELECTORS = (
    '[role="navigation"]',
    '[role="banner"]',
    '[role="contentinfo"]',
    '[role="complementary"]',
    '[aria-hidden="true"]',
    "[hidden]",
)

# Ordered from most preferred to least preferred; the richest candidate wins.
CONTENT_SELECTORS = (
    "main",
    "article",
    '[role="main"]',
    "#content",
    "#main-content",
    ".post-content",
    ".article-content",
    ".entry-content",
    ".markdown-body",
)

_UNRESOLVABLE_PREFIXES = (
    "javascript:",
    "vbscript:",
    "data:",
    "mailto:",
    "tel:",
    "sms:",
)

_MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MARKDOWN_LINE_PREFIX_RE = re.compile(r"^[#>\-*+\s]+", re.MULTILINE)
_MARKDOWN_EMPHASIS_RE = re.compile(r"[*_`~]+")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string with a Z suffix."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _squash(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(str(value).split())


def _or_none(value: str | None) -> str | None:
    cleaned = _squash(value)
    return cleaned or None


def _collect_meta(soup: BeautifulSoup) -> dict[str, str]:
    """Map lower-cased meta name/property/itemprop keys to their content."""
    meta: dict[str, str] = {}
    for tag in soup.find_all("meta"):
        content = tag.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        keys: list[str] = []
        for attr in ("property", "name", "itemprop", "http-equiv"):
            raw_key = tag.get(attr)
            if isinstance(raw_key, str) and raw_key.strip():
                keys.append(raw_key.strip().lower())
        for key in keys:
            # Prefer the first occurrence of a key.
            if key not in meta:
                meta[key] = _squash(content)
    return meta


def _iter_json_ld_objects(soup: BeautifulSoup) -> Iterable[dict[str, Any]]:
    """Yield every dict found in JSON-LD script tags (safe against bad JSON)."""
    for script in soup.find_all("script"):
        script_type = (script.get("type") or "").lower()
        if "ld+json" not in script_type:
            continue
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        stack: list[Any] = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                yield item
                graph = item.get("@graph")
                if isinstance(graph, list):
                    stack.extend(graph)
                for value in item.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)


def _author_from_value(author: Any) -> str:
    if isinstance(author, str):
        return _squash(author)
    if isinstance(author, dict):
        name = author.get("name") or author.get("@id")
        return _squash(name) if isinstance(name, str) else ""
    if isinstance(author, list):
        names = [_author_from_value(entry) for entry in author]
        return ", ".join(name for name in names if name)
    return ""


def _image_from_value(image: Any) -> str:
    if isinstance(image, str):
        return _squash(image)
    if isinstance(image, dict):
        for key in ("url", "contentUrl", "@id"):
            value = image.get(key)
            if isinstance(value, str) and value.strip():
                return _squash(value)
        return ""
    if isinstance(image, list):
        for entry in image:
            candidate = _image_from_value(entry)
            if candidate:
                return candidate
    return ""


def _extract_json_ld_fields(soup: BeautifulSoup) -> dict[str, str]:
    """Pull common article fields out of JSON-LD as metadata fallbacks."""
    fields: dict[str, str] = {}
    article_types = {
        "article",
        "newsarticle",
        "blogposting",
        "techarticle",
        "scholarlyarticle",
        "report",
        "webpage",
        "website",
    }
    objects = list(_iter_json_ld_objects(soup))
    # Prefer objects that look like articles over generic WebPage/Organization.
    ordered = sorted(
        objects,
        key=lambda obj: _is_article_like(obj, article_types),
        reverse=True,
    )
    for obj in ordered:
        if "title" not in fields and isinstance(obj.get("headline"), str):
            fields["title"] = _squash(obj["headline"])
        if "title" not in fields and _is_article_like(obj, article_types):
            name = obj.get("name")
            if isinstance(name, str) and name.strip():
                fields["title"] = _squash(name)
        if "description" not in fields and isinstance(obj.get("description"), str):
            fields["description"] = _squash(obj["description"])
        if "author" not in fields:
            author = _author_from_value(obj.get("author"))
            if author:
                fields["author"] = author
        if "publishedDate" not in fields:
            date = obj.get("datePublished")
            if isinstance(date, str) and date.strip():
                fields["publishedDate"] = _squash(date)
        if "ogImage" not in fields:
            image = _image_from_value(obj.get("image"))
            if image:
                fields["ogImage"] = image
    return fields


def _is_article_like(obj: dict[str, Any], article_types: set[str]) -> bool:
    raw_type = obj.get("@type")
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    for item in types:
        if isinstance(item, str) and item.strip().lower() in article_types:
            return True
    return False


def _first_meta(meta: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = meta.get(key.lower())
        if value:
            return value
    return ""


def _extract_metadata(
    soup: BeautifulSoup,
    base_url: str,
) -> dict[str, str | None]:
    meta = _collect_meta(soup)
    json_ld = _extract_json_ld_fields(soup)

    html_tag = soup.find("html")
    lang = ""
    if isinstance(html_tag, Tag):
        raw_lang = html_tag.get("lang")
        if isinstance(raw_lang, str):
            lang = _squash(raw_lang)
    if not lang:
        lang = _first_meta(meta, "content-language", "og:locale", "language")

    title = _first_meta(meta, "og:title", "twitter:title")
    if not title and soup.title is not None and soup.title.string:
        title = _squash(soup.title.string)
    if not title:
        title = json_ld.get("title", "")
    if not title:
        h1 = soup.find("h1")
        if isinstance(h1, Tag):
            title = _squash(h1.get_text(" ", strip=True))

    description = _first_meta(
        meta,
        "description",
        "og:description",
        "twitter:description",
    ) or json_ld.get("description", "")

    author = _first_meta(
        meta,
        "author",
        "article:author",
        "og:article:author",
        "dc.creator",
    ) or json_ld.get("author", "")

    published_date = _first_meta(
        meta,
        "article:published_time",
        "datepublished",
        "date",
        "dc.date",
        "dcterms.created",
        "pubdate",
    ) or json_ld.get("publishedDate", "")
    if not published_date:
        time_tag = soup.find("time", attrs={"datetime": True})
        if isinstance(time_tag, Tag):
            raw_datetime = time_tag.get("datetime")
            if isinstance(raw_datetime, str):
                published_date = _squash(raw_datetime)

    image = _first_meta(
        meta,
        "og:image",
        "og:image:url",
        "og:image:secure_url",
        "twitter:image",
        "twitter:image:src",
    ) or json_ld.get("ogImage", "")
    if image and not image.lower().startswith("data:"):
        image = urljoin(base_url, image)
    elif image.lower().startswith("data:"):
        image = ""

    return {
        "title": _or_none(title),
        "description": _or_none(description),
        "author": _or_none(author),
        "publishedDate": _or_none(published_date),
        "language": _or_none(lang),
        "ogImage": _or_none(image),
    }


def _effective_base_url(soup: BeautifulSoup, final_url: str) -> str:
    base_tag = soup.find("base", href=True)
    if isinstance(base_tag, Tag):
        href = base_tag.get("href")
        if isinstance(href, str) and href.strip():
            return urljoin(final_url, href.strip())
    return final_url


def _remove_boilerplate(soup: BeautifulSoup) -> None:
    for comment in soup.find_all(string=lambda node: isinstance(node, Comment)):
        comment.extract()

    for tag in soup.find_all(BOILERPLATE_TAGS):
        tag.decompose()

    for selector in BOILERPLATE_SELECTORS:
        for tag in soup.select(selector):
            if tag.parent is not None:
                tag.decompose()

    # Site-level <header> elements are boilerplate, but headers inside an
    # article/main usually contain the page's own title/hero, so keep those.
    for header in soup.find_all("header"):
        if header.find_parent(["article", "main"]) is None:
            header.decompose()


def _select_content(soup: BeautifulSoup) -> Tag | None:
    candidates: list[tuple[int, int, Tag]] = []
    seen: set[int] = set()
    for index, selector in enumerate(CONTENT_SELECTORS):
        for node in soup.select(selector):
            node_id = id(node)
            if node_id in seen:
                continue
            text = node.get_text(" ", strip=True)
            if not text and node.find("img") is None:
                continue
            seen.add(node_id)
            candidates.append((len(text), -index, node))
    if candidates:
        candidates.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        return candidates[0][2]
    if soup.body is not None:
        return soup.body
    return soup if isinstance(soup, Tag) else None


def _is_resolvable_url(raw: str) -> bool:
    lowered = raw.strip().lower()
    if not lowered or lowered.startswith("#"):
        return False
    return not lowered.startswith(_UNRESOLVABLE_PREFIXES)


def _resolve_urls_in_content(content: Tag, base_url: str) -> None:
    for anchor in content.find_all("a", href=True):
        raw = anchor.get("href")
        if not isinstance(raw, str):
            continue
        raw = raw.strip()
        if not _is_resolvable_url(raw):
            continue
        anchor["href"] = urljoin(base_url, raw)

    for img in content.find_all("img"):
        src = img.get("src")
        data_src = img.get("data-src")
        if isinstance(data_src, str) and data_src.strip():
            if (not isinstance(src, str) or not src.strip() or src.strip().lower().startswith("data:")):
                img["src"] = urljoin(base_url, data_src.strip())
                continue
        if isinstance(src, str):
            raw = src.strip()
            if raw and not raw.lower().startswith("data:") and not raw.lower().startswith("javascript:"):
                img["src"] = urljoin(base_url, raw)


def _extract_links(content: Tag, base_url: str) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    seen: set[str] = set()
    for anchor in content.find_all("a", href=True):
        raw = anchor.get("href")
        if not isinstance(raw, str):
            continue
        raw = raw.strip()
        if not _is_resolvable_url(raw):
            continue
        absolute = urljoin(base_url, raw)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        if absolute in seen:
            continue
        seen.add(absolute)
        links.append(
            {
                "text": _squash(anchor.get_text(" ", strip=True)),
                "url": absolute,
            }
        )
        if len(links) >= MAX_LINKS:
            break
    return links


def _html_to_markdown(content: Tag) -> str:
    raw_markdown = markdownify_html(
        content.decode_contents(),
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
        escape_asterisks=False,
        escape_underscores=False,
        autolinks=False,
    )
    text = raw_markdown.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = _MULTI_BLANK_LINES_RE.sub("\n\n", text)
    text = "".join(ch for ch in text if ch not in ("\u200b", "\ufeff"))
    return text.strip()


def _count_words(markdown: str) -> int:
    if not markdown.strip():
        return 0
    text = _MARKDOWN_IMAGE_RE.sub(" ", markdown)
    text = _MARKDOWN_LINK_RE.sub(r"\1", text)
    text = _MARKDOWN_LINE_PREFIX_RE.sub(" ", text)
    text = _MARKDOWN_EMPHASIS_RE.sub(" ", text)
    return len(text.split())


def _truncate(text: str, max_chars: int | None) -> str:
    if max_chars is None or max_chars <= 0 or len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    if max_chars > 80 and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip()


def extract_from_html(
    html: str,
    url: str,
    *,
    final_url: str | None = None,
    status_code: int = 200,
    include_links: bool = True,
    include_metadata: bool = True,
    max_chars: int = DEFAULT_MAX_CHARS,
    extracted_at: str | None = None,
) -> dict[str, Any]:
    """Convert one HTML document into an LLM-ready record.

    Args:
        html: Raw HTML source.
        url: Originally requested URL.
        final_url: URL after redirects (defaults to ``url``).
        status_code: HTTP status code of the fetched page.
        include_links: Include the ``links`` array in the output record.
        include_metadata: Populate title/description/author/date/language/image.
        max_chars: Maximum length of the returned Markdown (<= 0 means no limit).
        extracted_at: Override extraction timestamp (useful for tests).
    """
    final = final_url or url
    soup = BeautifulSoup(html or "", "html.parser")
    base_url = _effective_base_url(soup, final)

    metadata: dict[str, str | None]
    if include_metadata:
        metadata = _extract_metadata(soup, base_url)
    else:
        metadata = {
            "title": None,
            "description": None,
            "author": None,
            "publishedDate": None,
            "language": None,
            "ogImage": None,
        }

    _remove_boilerplate(soup)
    content = _select_content(soup)

    links: list[dict[str, str]] = []
    if content is not None:
        _resolve_urls_in_content(content, base_url)
        if include_links:
            links = _extract_links(content, base_url)
        markdown = _html_to_markdown(content)
        if not markdown:
            markdown = _squash(content.get_text(" ", strip=True))
    else:
        markdown = ""

    markdown = _truncate(markdown, max_chars)

    record: dict[str, Any] = {
        "url": url,
        "finalUrl": final,
        "title": metadata["title"],
        "description": metadata["description"],
        "author": metadata["author"],
        "publishedDate": metadata["publishedDate"],
        "language": metadata["language"],
        "ogImage": metadata["ogImage"],
        "markdown": markdown,
        "wordCount": _count_words(markdown),
    }
    if include_links:
        record["links"] = links
    record["statusCode"] = status_code
    record["extractedAt"] = extracted_at or utc_now_iso()
    return record


def build_error_record(
    url: str,
    error: str,
    *,
    status_code: int | None = None,
    final_url: str | None = None,
    extracted_at: str | None = None,
) -> dict[str, Any]:
    """Build a consistent dataset item for a URL that could not be extracted."""
    return {
        "url": url,
        "finalUrl": final_url or url,
        "title": None,
        "description": None,
        "author": None,
        "publishedDate": None,
        "language": None,
        "ogImage": None,
        "markdown": "",
        "wordCount": 0,
        "statusCode": status_code,
        "extractedAt": extracted_at or utc_now_iso(),
        "error": str(error),
    }
