"""Watch the R&DE hours page and linked holiday schedules for changes.

The page is prose and seasonal PDFs ("Fall Hours" inside hall cards, plus a
top-info-banner linking e.g. the Winter Break schedule PDF). We separate the
actual hours content and holiday links from noisy site chrome and the biweekly
dinner-specials banner, fingerprint both the page text and any linked holiday
documents, and hand the extracted bundle to bsdm/hours_sync.py when it moves.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from bs4 import BeautifulSoup

HOURS_URL = "https://rde.stanford.edu/dining-hospitality/dining-locations-hours"

# The hours section sits between the page title and the promotional blocks.
_START = re.compile(r"DINING LOCATIONS\s*&\s*HOURS", re.I)
_END = re.compile(r"Meet Your Dining Team", re.I)

_HOURS_LINK_RE = re.compile(
    r"\b(break|holiday|thanksgiving|winter|spring|summer|nso|closure|closures|hours|schedule|schedules)\b",
    re.I,
)
_SPECIALS_RE = re.compile(r"\b(dinner\s+specials|specials\s+calendar)\b", re.I)
_IGNORE_URL_RE = re.compile(
    r"(rdeapps\.stanford\.edu|maps\.app\.goo\.gl|google\.com/maps|maps\.google\.com"
    r"|operations-calendar|academic-calendars|studentservices\.stanford\.edu"
    r"|/mealplans|/eat-well|/dining-hall-staff|atriumcampus\.com)",
    re.I,
)


def fetch_page(timeout: int = 30) -> str:
    """The hours page itself. Also where bsdm/specials.py finds its link."""
    r = requests.get(HOURS_URL, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.text


def fetch_binary(url: str, timeout: int = 60) -> tuple[bytes, str]:
    """Download a linked schedule PDF or subpage."""
    r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.content, r.headers.get("Content-Type", "")


def _is_specials_banner(tag) -> bool:
    classes = set(tag.get("class") or [])
    if "paragraph-bg-cardinal-red" not in classes:
        return False
    text = tag.get_text(" ", strip=True)
    if _SPECIALS_RE.search(text) and not re.search(
        r"\b(break|closure|closed|reopen|hours\s+of\s+operation)\b", text, re.I
    ):
        return True
    return False


def _clean_lines(text: str) -> list[str]:
    text = re.sub(r"\n\s*\n+", "\n", text)
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def fetch_hours_text(timeout: int = 30, html: str | None = None) -> str:
    """Extract the hours section and any top holiday banner, without nav/specials noise."""
    raw = html if html is not None else fetch_page(timeout)
    soup = BeautifulSoup(raw, "html.parser")

    # Capture top holiday/break info banners (which sit outside the hero section)
    # before stripping site header/nav chrome.
    banner_lines: list[str] = []
    for banner in soup.select(".paragraph--type--top-info-banner, .field--name-field-content-top-banner"):
        for ln in _clean_lines(banner.get_text("\n")):
            if ln not in banner_lines:
                banner_lines.append(ln)
        banner.decompose()

    for tag in soup(["head", "script", "style", "noscript", "header", "nav", "footer"]):
        tag.decompose()
    for tag in list(soup.select(".paragraph-bg-cardinal-red")):
        if _is_specials_banner(tag):
            tag.decompose()

    lines = _clean_lines(soup.get_text("\n"))
    start = next((i for i, ln in enumerate(lines) if _START.search(ln)), 0)
    end = next((i for i, ln in enumerate(lines) if _END.search(ln)), len(lines))
    body_lines = lines[start:end]

    # Prepend top banner lines only when present so plain HTML fixtures keep their exact start.
    combined = [*banner_lines, *[ln for ln in body_lines if ln not in banner_lines]]
    return "\n".join(combined)


def find_hours_links(html: str, base: str = HOURS_URL) -> list[dict[str, str]]:
    """Find links to holiday/break schedule PDFs or pages on the hours page."""
    soup = BeautifulSoup(html, "html.parser")
    seen: dict[str, dict[str, str]] = {}

    def consider(anchor, *, from_top_banner: bool) -> None:
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            return
        abs_url = urljoin(base, href)
        label = re.sub(r"\s+", " ", anchor.get_text(" ", strip=True)).strip()
        if _IGNORE_URL_RE.search(abs_url):
            return
        if _SPECIALS_RE.search(label) and not re.search(
            r"\b(break|closure|closed|hours\s+of\s+operation)\b", label, re.I
        ):
            return
        url_words = unquote(abs_url).replace("_", " ").replace("-", " ")
        if not from_top_banner and not (_HOURS_LINK_RE.search(label) or _HOURS_LINK_RE.search(url_words)):
            return
        if abs_url not in seen:
            seen[abs_url] = {"url": abs_url, "label": label or abs_url.rsplit("/", 1)[-1]}

    for banner in soup.select(".paragraph--type--top-info-banner, .field--name-field-content-top-banner"):
        for a in banner.find_all("a", href=True):
            consider(a, from_top_banner=True)

    content = soup.select_one(".field--name-field-content")
    if content is not None:
        for item in content.select(".paragraph"):
            if _is_specials_banner(item):
                continue
            item_text = item.get_text(" ", strip=True)
            if _END.search(item_text):
                break
            for a in item.find_all("a", href=True):
                consider(a, from_top_banner=False)

    return list(seen.values())


def extract_attachment_text(url: str, blob: bytes, content_type: str = "") -> str:
    """Extract readable text and aligned tables from a linked PDF or HTML schedule."""
    if blob.lstrip().startswith(b"%PDF"):
        import pymupdf

        parts: list[str] = []
        with pymupdf.open(stream=blob, filetype="pdf") as doc:
            for page_num, page in enumerate(doc, 1):
                page_lines = [f"--- Page {page_num} ---"]
                try:
                    tables = page.find_tables().tables
                except Exception:
                    tables = []
                boxes = [t.bbox for t in tables if getattr(t, "bbox", None)]
                if boxes:
                    # Keep titles, headings, and footnotes outside table boxes;
                    # table text itself comes from table.extract() in clean row order.
                    outside = []
                    for block in sorted(page.get_text("blocks"), key=lambda b: (round(b[1], 1), b[0])):
                        if block[6] != 0:
                            continue
                        cx = (block[0] + block[2]) / 2
                        cy = (block[1] + block[3]) / 2
                        if any(bx0 <= cx <= bx1 and by0 <= cy <= by1 for bx0, by0, bx1, by1 in boxes):
                            continue
                        outside.extend(_clean_lines(block[4]))
                    raw_text = "\n".join(outside)
                else:
                    raw_text = "\n".join(_clean_lines(page.get_text("text")))
                if raw_text:
                    page_lines.append(raw_text)
                for idx, table in enumerate(tables, 1):
                    rows = []
                    for row in table.extract():
                        cells = [re.sub(r"\s+", " ", c or "").strip() for c in row]
                        if any(cells):
                            rows.append(" | ".join(cells))
                    if rows:
                        page_lines.append(f"Table {idx}:")
                        page_lines.extend(rows)
                parts.append("\n".join(page_lines))
        return "\n\n".join(parts)

    soup = BeautifulSoup(blob.decode("utf-8", errors="replace"), "html.parser")
    for tag in soup(["head", "script", "style", "noscript", "header", "nav", "footer"]):
        tag.decompose()
    target = soup.select_one("main") or soup.body or soup
    return "\n".join(_clean_lines(target.get_text("\n")))


def _bundle_digest(text: str, attachments: list[dict[str, str]]) -> str:
    if not attachments:
        return hashlib.sha256(text.encode()).hexdigest()
    payload = {
        "text": text,
        "attachments": [[a["url"], a["sha256"]] for a in attachments],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def fetch_hours_bundle(
    timeout: int = 30,
    html: str | None = None,
    fetcher=None,
) -> dict:
    """Fetch and extract the hours page text plus any linked holiday/break schedules."""
    page = html if html is not None else fetch_page(timeout)
    text = fetch_hours_text(timeout=timeout, html=page)
    links = find_hours_links(page)

    attachments: list[dict[str, str]] = []
    get_doc = fetcher or (lambda u: fetch_binary(u, timeout=max(timeout, 60)))
    for link in links:
        fetched = get_doc(link["url"])
        if isinstance(fetched, tuple):
            blob, ctype = fetched
        else:
            blob, ctype = fetched, ""
        att_sha = hashlib.sha256(blob).hexdigest()
        att_text = extract_attachment_text(link["url"], blob, ctype)
        attachments.append({
            "url": link["url"],
            "label": link["label"],
            "sha256": att_sha,
            "text": att_text,
        })

    return {
        "sha256": _bundle_digest(text, attachments),
        "url": HOURS_URL,
        "text": text,
        "attachments": attachments,
    }


def check(
    snapshot_path: Path,
    update: bool = False,
    html: str | None = None,
    fetcher=None,
    bundle: dict | None = None,
    write_first: bool = True,
) -> dict:
    """Compare the live hours section and linked holiday docs against the stored snapshot."""
    data = bundle if bundle is not None else fetch_hours_bundle(html=html, fetcher=fetcher)
    text = data["text"]
    attachments = data["attachments"]
    digest = data["sha256"]

    previous = None
    if snapshot_path.exists():
        previous = json.loads(snapshot_path.read_text())

    changed = previous is not None and previous.get("sha256") != digest
    first_run = previous is None

    if (first_run and write_first) or update:
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        record: dict = {"sha256": digest, "url": HOURS_URL, "text": text}
        if attachments:
            record["attachments"] = attachments
        snapshot_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")

    return {
        "changed": changed,
        "first_run": first_run,
        "sha256": digest,
        "previous_sha256": (previous or {}).get("sha256"),
        "text": text,
        "attachments": attachments,
        "bundle": data,
    }


def _snapshot_lines(data: dict) -> list[str]:
    lines = data.get("text", "").splitlines()
    for att in data.get("attachments", []):
        lines.append("")
        lines.append(f"=== Attachment: {att.get('label', '')} ({att.get('url', '')}) ===")
        lines.extend(att.get("text", "").splitlines())
    return lines


def diff(snapshot_path: Path, html: str | None = None, fetcher=None) -> str:
    """Unified diff of the stored snapshot against the live page and attachments."""
    if not snapshot_path.exists():
        return "(no snapshot yet)"
    old = _snapshot_lines(json.loads(snapshot_path.read_text()))
    new = _snapshot_lines(fetch_hours_bundle(html=html, fetcher=fetcher))
    return "\n".join(
        difflib.unified_diff(old, new, "snapshot", "live", lineterm="", n=2)
    )
