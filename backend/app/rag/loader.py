"""Stage 1 — Loading.

Fetch exactly the allowlisted Groww pages, extract their main content into
sections, and persist raw JSON + the manifest. No link-following, ever.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag

from app.core.config import get_settings
from app.rag.corpus import CORPUS, Scheme
from app.rag.manifest import read_manifest, write_manifest

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEADING_TAGS = ("h1", "h2", "h3", "h4")
NOISE_TAGS = ("script", "style", "noscript", "svg", "iframe", "form", "button", "nav", "footer", "aside")

# Text that betrays an out-of-corpus scheme card (see _is_scheme_card).
SCHEME_CARD_MARKERS = (
    "aum",
    "fund performance",
    "expense ratio",
    "1y returns",
    "nav",
    "min investment",
)

# Sections that are performance/holdings/marketing noise and out of the PRD's
# factual scope. Dropping them keeps retrieval focused and avoids conflicting
# numbers (e.g. the AMC page's scheme table vs. the scheme's own page).
DENY_HEADINGS = (
    "return calculator",
    "returns calculator",
    "holdings",
    "compare similar funds",
    "returns and rankings",
    "understand terms",
    "list of hdfc mutual fund",
    "why invest with groww",
    "view mutual funds from other amcs",
    "let's have a closer look",
)

# If an ancestor's text contains any of these, it is page chrome, not content.
FOOTER_MARKERS = (
    "© 2016-2026 Groww",
    "Top Gainers Stocks",
    "Top Losers Stocks",
    "Bug Bounty",
    "Mutual Funds Categories",
    # Groww's footer mega-menu sits *before* the page h1 in the DOM.
    "AMC/Fund Houses",
    "Fund Categories",
)

MAX_ROOT_TEXT = 90_000
MAX_SECTION_CHARS = 15_000
MIN_SECTION_CHARS = 25

_WS_RE = re.compile(r"\s+")


def normalize_ws(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def extract_sections(html: str) -> tuple[str, list[dict]]:
    """Return (page_title, [{heading, text}]) for a Groww page."""
    soup = BeautifulSoup(html, "lxml")

    h1 = soup.find("h1")
    page_title = normalize_ws(h1.get_text(" ")) if h1 else _html_title(soup)

    for tag in soup(list(NOISE_TAGS)):
        tag.decompose()

    root = find_content_root(soup)
    materialize_tables(root)

    sections: list[dict] = []
    heading = "Overview"
    buffer: list[str] = []

    def flush() -> None:
        text = normalize_ws(" ".join(buffer))
        if not text or len(text) < MIN_SECTION_CHARS:
            return
        if _is_denied(heading) or _is_scheme_card(heading, text):
            return
        sections.append({"heading": heading, "text": text[:MAX_SECTION_CHARS]})

    for element in root.descendants:
        if isinstance(element, Tag) and element.name in HEADING_TAGS:
            # h1 is the page title (captured separately); keep the leading
            # facts — expense ratio, risk, min SIP — in the "Overview" section.
            if element.name == "h1":
                continue
            flush()
            heading = normalize_ws(element.get_text(" ")) or heading
            buffer = []
        elif isinstance(element, NavigableString):
            if element.parent is not None and element.parent.name in HEADING_TAGS:
                continue
            text = str(element).strip()
            if text:
                buffer.append(text)

    flush()
    return page_title, merge_duplicate_headings(sections)


def _is_scheme_card(heading: str, text: str) -> bool:
    """Detect the 'other schemes' cards on the AMC page.

    Groww lists HDFC schemes that are outside our 5-scheme allowlist as
    headings, each followed by an AUM/returns snapshot. Those numbers are
    not in the corpus and must never be retrievable.
    """
    if not heading.lower().startswith("hdfc "):
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in SCHEME_CARD_MARKERS)


def merge_duplicate_headings(sections: list[dict]) -> list[dict]:
    """Fold repeated headings (e.g. two 'Fund management' blocks) together."""
    merged: list[dict] = []
    seen: dict[str, int] = {}
    for section in sections:
        key = section["heading"].strip().lower()
        position = seen.get(key)
        if position is not None:
            current = merged[position]
            combined = f"{current['text']} {section['text']}"
            if len(combined) <= MAX_SECTION_CHARS:
                current["text"] = combined
                continue
        seen.setdefault(key, len(merged))
        merged.append(dict(section))
    return merged


def find_content_root(soup: BeautifulSoup) -> Tag:
    """Climb from the page's h1 until the wrapper stops being main content."""
    h1 = soup.find("h1")
    if h1 is None:
        return soup.body or soup

    root: Tag = h1
    while root.parent is not None and isinstance(root.parent, Tag):
        parent = root.parent
        if parent.name == "body":
            break
        parent_text = parent.get_text(" ", strip=True)
        if any(marker in parent_text for marker in FOOTER_MARKERS):
            break
        if len(parent_text) > MAX_ROOT_TEXT:
            break
        root = parent
    return root


def materialize_tables(root: Tag) -> None:
    """Replace tables with ' | '-joined rows so values survive text extraction."""
    for table in root.find_all("table"):
        rows: list[str] = []
        for tr in table.find_all("tr"):
            cells = [
                normalize_ws(cell.get_text(" ", strip=True))
                for cell in tr.find_all(["th", "td"])
            ]
            cells = [cell for cell in cells if cell]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            table.replace_with(NavigableString("\n" + "\n".join(rows) + "\n"))
        else:
            table.decompose()


def _is_denied(heading: str) -> bool:
    lowered = heading.lower()
    return any(denied in lowered for denied in DENY_HEADINGS)


def _html_title(soup: BeautifulSoup) -> str:
    title = soup.find("title")
    return normalize_ws(title.get_text(" ")) if title else "Untitled"


def fetch_page(scheme: Scheme, client: httpx.Client) -> dict:
    """Fetch one allowlisted URL and return its raw page record."""
    response = client.get(scheme.url)
    response.raise_for_status()

    page_title, sections = extract_sections(response.text)
    if scheme.title_must_contain and scheme.title_must_contain not in page_title:
        raise ValueError(
            f"{scheme.url} returned title {page_title!r}; expected it to contain "
            f"{scheme.title_must_contain!r}. The slug may now point elsewhere."
        )
    if len(sections) < 3:
        raise ValueError(
            f"Only {len(sections)} sections extracted from {scheme.url}; "
            "the page layout may have changed."
        )

    payload = {
        "scheme_id": scheme.scheme_id,
        "scheme_name": scheme.scheme_name,
        "url": scheme.url,
        "page_title": page_title,
        "fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sections": sections,
    }
    payload["content_hash"] = content_hash(sections)
    payload["chars"] = sum(len(section["text"]) for section in sections)
    return payload


def content_hash(sections: list[dict]) -> str:
    canonical = json.dumps(sections, sort_keys=True, ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_raw_pages() -> list[dict]:
    """Read the 5 raw JSON pages from disk (no network) in corpus order."""
    raw_dir = Path(get_settings().raw_dir)
    pages: list[dict] = []
    missing: list[str] = []
    for scheme in CORPUS:
        path = raw_dir / f"{scheme.scheme_id}.json"
        if not path.exists():
            missing.append(str(path))
            continue
        pages.append(json.loads(path.read_text(encoding="utf-8")))

    if missing:
        raise FileNotFoundError(
            "Missing raw pages: "
            + ", ".join(missing)
            + ". Run `python -m scripts.ingest --load-only` first."
        )
    return pages


def load_corpus(force: bool = False, client: httpx.Client | None = None) -> list[dict]:
    """Load every allowlisted page. Never touches any other URL."""
    settings = get_settings()
    raw_dir = Path(settings.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)

    previous = {
        page.get("scheme_id"): page
        for page in read_manifest().get("pages", [])
        if page.get("scheme_id")
    }

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"},
            follow_redirects=True,
            timeout=30.0,
        )

    results: list[dict] = []
    requests_made = 0
    try:
        for scheme in CORPUS:
            raw_file = raw_dir / f"{scheme.scheme_id}.json"
            prior = previous.get(scheme.scheme_id)

            requests_made += 1
            try:
                page = fetch_page(scheme, client)
            except Exception as exc:  # noqa: BLE001 — one page failing must not abort the run
                logger.exception("Failed to load %s", scheme.url)
                if prior and raw_file.exists():
                    results.append(
                        {**prior, "status": "failed", "error": str(exc), "changed": False}
                    )
                else:
                    results.append(
                        {
                            "scheme_id": scheme.scheme_id,
                            "scheme_name": scheme.scheme_name,
                            "url": scheme.url,
                            "status": "failed",
                            "error": str(exc),
                            "changed": False,
                        }
                    )
                continue

            unchanged = (
                not force
                and raw_file.exists()
                and prior is not None
                and prior.get("content_hash") == page["content_hash"]
            )

            if unchanged:
                results.append(
                    {
                        **prior,
                        "status": "ok",
                        "changed": False,
                        "sections": len(page["sections"]),
                    }
                )
            else:
                raw_file.write_text(
                    json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8"
                )
                results.append(
                    {
                        "scheme_id": page["scheme_id"],
                        "scheme_name": page["scheme_name"],
                        "url": page["url"],
                        "page_title": page["page_title"],
                        "status": "ok",
                        "fetched_at": page["fetched_at"],
                        "content_hash": page["content_hash"],
                        "sections": len(page["sections"]),
                        "chars": page["chars"],
                        "changed": True,
                    }
                )

            time.sleep(0.5)  # be polite: one request at a time
    finally:
        if owns_client:
            client.close()

    write_manifest(results, mode="load")
    logger.info(
        "Load complete: %d HTTP requests for %d allowlisted pages",
        requests_made,
        len(CORPUS),
    )
    return results
