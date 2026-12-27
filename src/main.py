"""Apify Actor entry point: fetch webpages and push clean Markdown records."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

from .extractor import (
    DEFAULT_MAX_CHARS,
    build_error_record,
    extract_from_html,
    utc_now_iso,
)

CHARGE_EVENT_NAME = "page_extracted"
DEFAULT_TIMEOUT_SECONDS = 30
MIN_MAX_CHARS = 100
MAX_MAX_CHARS = 500_000
MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 120
MAX_CONCURRENT_REQUESTS = 5

USER_AGENT = (
    "Mozilla/5.0 (compatible; SmartWebMarkdownActor/1.0; "
    "+https://github.com/Hwaple02/smart-web-markdown-actor)"
)

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.1",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _clean_headers(raw_headers: Any) -> dict[str, str]:
    if not isinstance(raw_headers, dict):
        return {}
    cleaned: dict[str, str] = {}
    for key, value in raw_headers.items():
        if not isinstance(key, str) or not key.strip():
            continue
        if value is None:
            continue
        cleaned[key.strip()] = str(value)
    return cleaned


def parse_targets(raw_input: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize ``startUrls`` / ``urls`` into deduplicated fetch targets."""
    targets: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_target(raw_url: Any, headers: Any = None) -> None:
        if not isinstance(raw_url, str):
            return
        url = raw_url.strip()
        if not url:
            return
        parsed = httpx.URL(url)
        if parsed.scheme not in ("http", "https") or not parsed.host:
            Actor.log.warning(f"Skipping unsupported URL: {url!r}")
            return
        if url in seen:
            return
        seen.add(url)
        targets.append({"url": url, "headers": _clean_headers(headers)})

    start_urls = raw_input.get("startUrls") or []
    if isinstance(start_urls, (str, dict)):
        start_urls = [start_urls]
    if isinstance(start_urls, list):
        for item in start_urls:
            if isinstance(item, str):
                add_target(item)
            elif isinstance(item, dict):
                add_target(item.get("url"), item.get("headers"))

    urls = raw_input.get("urls") or []
    if isinstance(urls, (str, dict)):
        urls = [urls]
    if isinstance(urls, list):
        for item in urls:
            if isinstance(item, str):
                add_target(item)
            elif isinstance(item, dict):
                add_target(item.get("url"), item.get("headers"))

    return targets


def _is_text_like_content_type(content_type: str) -> bool:
    if not content_type:
        return True
    if content_type.startswith("text/"):
        return True
    return content_type in {
        "application/xhtml+xml",
        "application/xml",
        "application/json",
        "application/ld+json",
        "application/rss+xml",
        "application/atom+xml",
    }


async def _emit_error(
    url: str,
    error: str,
    *,
    status_code: int | None,
    final_url: str | None,
    extracted_at: str,
) -> None:
    record = build_error_record(
        url,
        error,
        status_code=status_code,
        final_url=final_url,
        extracted_at=extracted_at,
    )
    await Actor.push_data(record)
    Actor.log.warning(f"Failed to extract {url}: {error}")


async def _charge_for_page(url: str) -> None:
    """Charge one PPE event, silently skipping when not running with PPE."""
    try:
        await Actor.charge(CHARGE_EVENT_NAME, count=1)
    except Exception as exc:  # noqa: BLE001 - local runs / non-PPE actors have no event
        Actor.log.debug(f"PPE charge skipped for {url}: {exc}")


async def process_target(
    client: httpx.AsyncClient,
    target: dict[str, Any],
    *,
    include_links: bool,
    include_metadata: bool,
    max_chars: int,
    timeout_seconds: float,
) -> None:
    url: str = target["url"]
    extracted_at = utc_now_iso()
    headers = {**DEFAULT_HEADERS, **target.get("headers", {})}

    try:
        response = await client.get(url, headers=headers)
    except httpx.TimeoutException:
        await _emit_error(
            url,
            f"Request timed out after {timeout_seconds:g}s",
            status_code=None,
            final_url=None,
            extracted_at=extracted_at,
        )
        return
    except httpx.HTTPError as exc:
        await _emit_error(
            url,
            f"HTTP request failed: {exc}",
            status_code=None,
            final_url=None,
            extracted_at=extracted_at,
        )
        return
    except Exception as exc:  # noqa: BLE001 - never fail the batch for one URL
        await _emit_error(
            url,
            f"Unexpected fetch error: {exc}",
            status_code=None,
            final_url=None,
            extracted_at=extracted_at,
        )
        return

    final_url = str(response.url)
    status_code = response.status_code

    if status_code >= 400:
        reason = response.reason_phrase or ""
        await _emit_error(
            url,
            f"HTTP {status_code} {reason}".strip(),
            status_code=status_code,
            final_url=final_url,
            extracted_at=extracted_at,
        )
        return

    content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
    if not _is_text_like_content_type(content_type):
        await _emit_error(
            url,
            f"Unsupported content type: {content_type}",
            status_code=status_code,
            final_url=final_url,
            extracted_at=extracted_at,
        )
        return

    try:
        html = response.text
        record = extract_from_html(
            html,
            url=url,
            final_url=final_url,
            status_code=status_code,
            include_links=include_links,
            include_metadata=include_metadata,
            max_chars=max_chars,
            extracted_at=extracted_at,
        )
    except Exception as exc:  # noqa: BLE001 - defensive per-URL handling
        await _emit_error(
            url,
            f"Extraction failed: {exc}",
            status_code=status_code,
            final_url=final_url,
            extracted_at=extracted_at,
        )
        return

    await Actor.push_data(record)
    Actor.log.info(
        f"Extracted {status_code} {url} -> {len(record['markdown'])} chars, "
        f"{record['wordCount']} words"
    )

    # Only charge for pages that produced actual Markdown content.
    if record.get("markdown"):
        await _charge_for_page(url)


async def run_actor() -> None:
    async with Actor:
        raw_input = await Actor.get_input() or {}
        if not isinstance(raw_input, dict):
            raw_input = {}

        targets = parse_targets(raw_input)
        include_links = bool(raw_input.get("includeLinks", True))
        include_metadata = bool(raw_input.get("includeMetadata", True))
        max_chars = _clamp_int(
            raw_input.get("maxChars", DEFAULT_MAX_CHARS),
            DEFAULT_MAX_CHARS,
            MIN_MAX_CHARS,
            MAX_MAX_CHARS,
        )
        timeout_seconds = _clamp_int(
            raw_input.get("timeoutSeconds", DEFAULT_TIMEOUT_SECONDS),
            DEFAULT_TIMEOUT_SECONDS,
            MIN_TIMEOUT_SECONDS,
            MAX_TIMEOUT_SECONDS,
        )

        if not targets:
            Actor.log.warning(
                "No valid http(s) URLs were provided in 'startUrls' or 'urls'. Nothing to extract."
            )
            return

        Actor.log.info(
            f"Extracting {len(targets)} URL(s) "
            f"(includeLinks={include_links}, includeMetadata={include_metadata}, "
            f"maxChars={max_chars}, timeoutSeconds={timeout_seconds})"
        )

        timeout = httpx.Timeout(float(timeout_seconds))
        limits = httpx.Limits(max_connections=10, max_keepalive_connections=5)
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            limits=limits,
        ) as client:

            async def worker(target: dict[str, Any]) -> None:
                async with semaphore:
                    await process_target(
                        client,
                        target,
                        include_links=include_links,
                        include_metadata=include_metadata,
                        max_chars=max_chars,
                        timeout_seconds=timeout_seconds,
                    )

            await asyncio.gather(*(worker(target) for target in targets))

        Actor.log.info("Run finished.")


async def main() -> None:
    await run_actor()
