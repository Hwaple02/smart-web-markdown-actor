# Apify Store Listing — Copy & Paste

Use these fields when publishing **Smart Web Markdown Extractor** in Apify Console → Publishing.

---

## Display information

**Title (Store name):**
Smart Web Markdown Extractor

**SEO title (40–50 chars recommended):**
Webpage to Markdown & Metadata Extractor

**Tagline / short description:**
Turn any public webpage into clean, LLM-ready Markdown with structured metadata and absolute links — no headless browser, zero CAPTCHA, ultra-low compute cost.

**Full description (copy-paste):**

> Turn public webpages into clean, LLM-ready Markdown with structured metadata and absolute links.
>
> Smart Web Markdown Extractor is a lightweight pure-Python Actor built for AI agents, RAG pipelines, researchers, and content teams. It fetches static HTML with `httpx`, strips boilerplate (scripts, styles, navigation, footers, sidebars, forms, hidden elements), selects the main content, and converts it to tidy Markdown with absolute links and images.
>
> **What you get for every URL:**
> - `markdown` — clean main-content Markdown, truncated to your `maxChars` limit
> - `title`, `description`, `author`, `publishedDate`, `language`, `ogImage` — from Open Graph, Twitter cards, meta tags, JSON-LD, `<title>`, `<time>`, and `<h1>`
> - `links` — optional deduplicated absolute links found in the main content
> - `wordCount`, `statusCode`, `finalUrl`, `extractedAt`
>
> **Why it is different:**
> - **No headless Chromium** — pure Python on a 256 MB footprint, so it starts fast and costs a fraction of a browser-based scraper.
> - **Batch-safe** — a 404, timeout, DNS error, or binary file never stops the run. Failed URLs get an error record and are **not charged**.
> - **Pay-Per-Event friendly** — you pay only for pages that produce non-empty Markdown.
> - **Zero-CAPTCHA, legal by design** — public HTTP(S) pages only; no login bypass, no paywall circumvention, no CAPTCHA solving.
>
> **Best for:** RAG ingestion, LLM context preparation, AI-agent browsing, documentation-to-Markdown conversion, bulk metadata audits, and link extraction.
>
> **Limitations:** JavaScript-rendered single-page apps may return partial content. Sites that block automated requests return HTTP 403/429 and are recorded as error items.

**Category:**
- Primary: **Developer tools** (`DEVELOPER_TOOLS`)
- Secondary: **AI** (`AI` / AI & ML) and **SEO tools** (`SEO_TOOLS`)

**Tags / keywords:**
`webpage-to-markdown`, `html-to-markdown`, `markdown`, `llm`, `rag`, `ai-agents`, `content-extraction`, `metadata-extractor`, `link-extractor`, `web-scraper`, `developer-tools`, `seo-tools`, `beautifulsoup`, `python`

**Sample input (prefill):**

```json
{
  "startUrls": [
    { "url": "https://example.com" }
  ],
  "includeLinks": true,
  "includeMetadata": true,
  "maxChars": 20000,
  "timeoutSeconds": 30
}
```

**Suggested icon idea:** a clean "page → `# Markdown`" glyph in dark blue/white, readable at small Store tile size.

---

## Monetization — Pay-Per-Event (PPE) setup

In **Publishing → Monetization → Set up monetization**, use these values:

| Setting | Value |
| --- | --- |
| Pricing model | **Pay-Per-Event** |
| Primary event | `page_extracted` |
| Event title | `page` (shown as "X pages" in billing) |
| Event description | `One public webpage fetched and converted into clean Markdown with metadata and links.` |
| Recommended price | **$0.002 per page = $2.00 per 1,000 pages** |
| Synthetic `apify-actor-start` | Keep at default (**$0.00005/start = $0.05 per 1,000 starts**) — Apify covers first 5s compute |
| Synthetic `apify-default-dataset-item` | **Remove or disable** (avoid charging twice per page) |
| Charged when | Page fetched successfully **and** non-empty Markdown produced — 404s, timeouts, DNS errors, unsupported content types are **not** charged |

### Optional discount tiers

| Tier | Suggested price per `page_extracted` | Per 1,000 pages |
| --- | --- | --- |
| Free / Bronze | $0.002 | $2.00 |
| Silver | $0.0018 | $1.80 |
| Gold | $0.0015 | $1.50 |

### Margin math (per 1,000 pages, estimate — verify in Console)

| Line | Estimate |
| --- | --- |
| Revenue at $0.002/page | $2.00 |
| Creator share (Apify keeps 20%; creator gets **80%**) | $1.60 |
| Platform compute: 256 MB RAM × ~1.5–3 s/page + start/run overhead ($0.20/CU) | ≈ $0.01–$0.03 |
| Data transfer + dataset storage/compute | ≈ $0.01–$0.02 |
| **Estimated creator profit** | **≈ $1.55–$1.58 per 1,000 pages (≈ 96–98% margin)** |

> Why Apify charges $2.00: $0.002/page is in line with lightweight scraping Actors and is easy to justify to users — while pure-Python extraction keeps platform costs near zero. Validate exact compute usage in Console after 2–3 test runs and adjust by ±20% if needed.
>
> Formula from Apify docs: `profit = (0.8 × revenue) − platform costs`.

---

## Pre-publish checklist & KYC reminder

- [ ] **Complete Apify billing & payout details** (Console → Settings/Billing) — required before monetization is available.
- [ ] **Complete Apify identity verification (KYC)** — Actors from developers who have not passed KYC are excluded from runnable Apify Store search results, and payouts require verified identity/billing. Have a government-issued ID ready in Console → Account/Settings → Identity verification.
- [ ] Accept the **Apify Store Publishing Terms**.
- [ ] **Build and run the Actor at least once** in Console.
- [ ] Confirm README, input schema, dataset schema, sample output, and logo are filled in.
- [ ] Confirm source visibility: leave "Hide source files from Actor detail" unchecked if you want the public repo to be eligible for the Apify Open Source Fair Share program.
- [ ] After publishing, verify `https://apify.com/<your-username>/smart-web-markdown-actor` loads in a private window.

---

## 3-step Apify Console import

1. **Link GitHub repo:** Log in at `console.apify.com` → **Development → My Actors → Develop new → Connect Git → GitHub**, authorize the Apify GitHub App for `Hwaple02/smart-web-markdown-actor`, choose repository `Hwaple02/smart-web-markdown-actor`, branch `main`, root folder `.`.
2. **Build:** Click **Build** — Apify reads `.actor/actor.json`, builds the `Dockerfile` (`apify/actor-python:3.12`), and installs `requirements.txt`. Wait for a green **Start** button.
3. **Monetize & publish:** In the **Publishing** tab set up PPE (`page_extracted`, $0.002/page, primary event, disable `apify-default-dataset-item`), add logo/sample output, accept terms, and click **Publish on Store**.

**Alternative with Apify CLI (no Git integration):**

```bash
npm install -g apify-cli
apify login
apify push
```

The push uses `.actor/actor.json` to create/update the Actor named `smart-web-markdown-actor` on your account and starts a build.
