# Smart Web Markdown Extractor

**Turn any public webpage into clean, LLM-ready Markdown — with structured metadata and absolute links. No headless browser, no CAPTCHA solving, tiny compute footprint.**

Built for AI agents, RAG pipelines, researchers, and content teams who need readable page content instead of raw HTML. It uses lightweight pure Python (`httpx` + `BeautifulSoup` + `markdownify`), so it runs on a fraction of the memory and time of a Chromium-based scraper — making it fast, cheap, and Pay-Per-Event friendly.

---

## Features

- **Clean Markdown from the main content** — picks `<main>`, `<article>`, `[role="main"]`, and common article containers, then converts headings, lists, links, images, tables, code, and emphasis into tidy Markdown.
- **Boilerplate removal** — strips `<script>`, `<style>`, `<nav>`, `<footer>`, `<aside>`, forms, buttons, hidden elements, site-level headers, comments, and iframes before conversion.
- **Structured metadata** — extracts `title`, `description`, `author`, `publishedDate`, `language`, and `ogImage` from Open Graph, Twitter cards, standard meta tags, JSON-LD, `<title>`, `<time>`, and first `<h1>`.
- **Absolute links & images** — resolves relative URLs using the final URL (and `<base href>`), deduplicates links, and supports lazy-loaded images (`data-src`).
- **Per-page size control** — `maxChars` truncates long pages so they fit your LLM context budget.
- **Batch-safe error handling** — one 404, timeout, DNS failure, or unsupported content type never crashes the run. Each failed URL gets an error record with `error` and `markdown: ""`.
- **Pay-Per-Event ready** — charges `page_extracted` once per successfully extracted page with non-empty Markdown. Failed pages are not charged. Works locally and outside PPE without breaking.
- **Ultra-low compute cost** — default 256 MB RAM, no Chromium, up to 5 concurrent HTTP requests. No proxies or external APIs are required.
- **Legal and ethical by design** — fetches public HTTP(S) pages only. No login bypass, no CAPTCHA solving, no paywall circumvention.

## Use cases

- Feed webpages into RAG pipelines, vector stores, and LLM context windows.
- Give AI agents a lightweight "read this page" tool.
- Convert documentation, articles, and research papers into Markdown notes.
- Audit page metadata (title, description, OG image, author, date) in bulk.
- Extract every outbound link from a page's main content.

## Input example

```json
{
  "startUrls": [
    { "url": "https://example.com/article" },
    { "url": "https://example.org/blog/post" }
  ],
  "urls": ["https://another.example/page"],
  "includeLinks": true,
  "includeMetadata": true,
  "maxChars": 20000,
  "timeoutSeconds": 30
}
```

### Input parameters

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `startUrls` | array | `[{ "url": "https://example.com" }]` | Webpages to extract. Items can be objects with a `url` (and optional custom `headers`) or plain URL strings. |
| `urls` | array of strings | `[]` | Alternative plain URL list. Merged with `startUrls` and deduplicated. |
| `includeLinks` | boolean | `true` | Include the `links` array (`{ "text", "url" }`) extracted from the cleaned main content. |
| `includeMetadata` | boolean | `true` | Populate title, description, author, published date, language, and OG image. |
| `maxChars` | integer | `20000` | Maximum Markdown length per page (100–500,000). Longer output is truncated. |
| `timeoutSeconds` | integer | `30` | Per-URL HTTP timeout in seconds (5–120). |

Only `http://` and `https://` URLs are accepted; other schemes are skipped with a warning.

## Output example

One dataset item is written per requested URL:

```json
{
  "url": "https://example.com/blog/post",
  "finalUrl": "https://example.com/blog/post",
  "title": "How to Feed Webpages to LLMs",
  "description": "A short guide to extracting clean Markdown from webpages.",
  "author": "Jane Doe",
  "publishedDate": "2026-01-15T08:30:00Z",
  "language": "en",
  "ogImage": "https://example.com/images/og.png",
  "markdown": "# How to Feed Webpages to LLMs\n\nThe **main content** goes here...\n\n- First point\n- Second point",
  "wordCount": 412,
  "links": [
    {
      "text": "documentation",
      "url": "https://example.com/docs/getting-started"
    }
  ],
  "statusCode": 200,
  "extractedAt": "2026-12-27T12:40:39Z"
}
```

If a URL fails (HTTP error, timeout, DNS failure, unsupported binary content type), the Actor still writes a record and continues:

```json
{
  "url": "https://example.com/missing",
  "finalUrl": "https://example.com/missing",
  "title": null,
  "description": null,
  "author": null,
  "publishedDate": null,
  "language": null,
  "ogImage": null,
  "markdown": "",
  "wordCount": 0,
  "statusCode": 404,
  "extractedAt": "2026-12-27T12:40:39Z",
  "error": "HTTP 404 Not Found"
}
```

### Output fields

| Field | Description |
| --- | --- |
| `url` | Original requested URL. |
| `finalUrl` | URL after redirects. |
| `title` | Open Graph / Twitter title, `<title>`, JSON-LD headline, or first `<h1>`. `null` if `includeMetadata` is false. |
| `description` | Meta description, Open Graph description, or JSON-LD description. |
| `author` | Meta author, `article:author`, or JSON-LD author. |
| `publishedDate` | `article:published_time`, date meta tag, JSON-LD `datePublished`, or `<time datetime>`. |
| `language` | `<html lang>`, meta content-language, or `og:locale`. |
| `ogImage` | Absolute Open Graph / Twitter / JSON-LD image URL. |
| `markdown` | Clean Markdown from the main content, truncated to `maxChars`. |
| `wordCount` | Word count of the returned Markdown. |
| `links` | Optional (`includeLinks: true`). Absolute links from the main content, max 200, deduplicated. |
| `statusCode` | HTTP status code (`null` if the request failed before a response). |
| `extractedAt` | ISO 8601 UTC extraction timestamp. |
| `error` | Present only on failed URLs. |

## Pricing suggestion (Pay-Per-Event)

This Actor is designed for **Pay-Per-Event** monetization with a single custom event:

- **Event name:** `page_extracted`
- **Event title:** `page` (or `Extracted page`)
- **Event description:** `One webpage fetched and converted into clean Markdown with metadata and links.`
- **Recommended price:** **$0.002 per event = $2.00 per 1,000 pages**
- **Primary event:** `page_extracted`

### Why this price works

| Item (per 1,000 pages) | Estimate |
| --- | --- |
| Revenue at $0.002/page | $2.00 |
| Creator share (80% of PPE revenue) | $1.60 |
| Platform compute (256 MB RAM, ~1.5–3 s/page; ~$0.004–$0.03) | ≈ $0.01–$0.03 |
| Data transfer + dataset storage | ≈ $0.01–$0.02 |
| **Estimated creator profit** | **≈ $1.55–$1.58 (≈ 96–98% margin)** |

- Compute estimates assume typical pages of ~50–150 KB. Verify real usage in Apify Console after your first test runs.
- `page_extracted` is charged **only after** a page yields non-empty Markdown, so failed URLs cost users nothing.
- Keep the synthetic `apify-actor-start` event at its default (~$0.05 per 1,000 starts; Apify covers the first 5 seconds of compute).
- Remove/disable the synthetic `apify-default-dataset-item` event so users are not double-charged per page.

## Local run

### 1. Install dependencies and run tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest
pytest -v
```

### 2. Run the Actor locally

Using the Apify CLI:

```bash
npm install -g apify-cli
apify run --input-file=examples/input.json
```

Or directly with Python and the Apify SDK's local storage:

```bash
mkdir -p storage/key_value_stores/default
cp examples/input.json storage/key_value_stores/default/INPUT.json
APIFY_LOCAL_STORAGE_DIR=./storage python3 -m src
cat storage/datasets/default/000000001.json
```

Outside a PPE-configured Actor, the SDK logs a harmless warning that the charge was ignored. No error is raised.

## Deploy to Apify (3 steps)

1. In Apify Console, open **Development → My Actors → Develop new → Connect Git**, choose GitHub, and select `Hwaple02/smart-web-markdown-actor` (root `.actor/actor.json`, default branch `main`).
2. Click **Build**. The `Dockerfile` builds on `apify/actor-python:3.12` and installs `requirements.txt`.
3. Open the **Publishing** tab, configure monetization (`page_extracted` at $0.002/event, primary event), add a logo/sample output, accept the Store Publishing Terms, and publish to the Apify Store.

Alternative without Git integration:

```bash
npm install -g apify-cli
apify login
apify push
```

## Project structure

```
.
├── .actor/
│   ├── actor.json           # Apify Actor specification v1
│   ├── input_schema.json    # Console UI form
│   └── dataset_schema.json  # Dataset fields + overview/content views
├── examples/
│   └── input.json           # Sample input
├── src/
│   ├── __init__.py
│   ├── __main__.py          # `python3 -m src` entry point
│   ├── extractor.py         # HTML -> Markdown, metadata, links
│   └── main.py              # Apify Actor orchestration + PPE charging
├── tests/
│   └── test_extractor.py    # Unit tests
├── APIFY_STORE_LISTING.md   # Copy-paste Store listing + pricing + KYC reminder
├── Dockerfile
├── requirements.txt
└── README.md
```

## Limitations & responsible use

- **Static HTML only:** JavaScript-rendered pages (SPAs, infinite scroll, client-side auth walls) may return limited or empty content. This is a deliberate trade-off that keeps the Actor cheap and fast.
- **Public pages only:** The Actor does not log in, solve CAPTCHAs, rotate residential proxies, or bypass paywalls/consent walls. Sites that block automated clients will return HTTP 403/429 and be recorded as error items.
- **Respect the rules:** Only extract pages you are allowed to access. Follow each website's terms of service, `robots.txt`, copyright, and privacy rules. Do not use the output to republish copyrighted content.
- **No browser features:** No screenshots, cookies persistence, or form submission. Custom request `headers` can be passed per `startUrls` item if a page requires a specific `Accept-Language`.

## License

MIT License — see [LICENSE](LICENSE).
