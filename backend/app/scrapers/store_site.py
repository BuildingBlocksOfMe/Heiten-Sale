from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.scrapers.base import DealCandidate
from app.scrapers.http import fetch_html
from app.utils import compact_whitespace


def scrape_store_site(url: str, *, keyword: str = "", prefecture: str | None = None) -> list[DealCandidate]:
    """
    MVP: Crawl a single page and extract internal links whose text matches keyword (if provided).
    """
    html = fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    base = url
    base_host = urlparse(url).netloc
    kw = keyword.strip()

    results: list[DealCandidate] = []
    seen: set[str] = set()

    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href:
            continue
        abs_url = urljoin(base, href)
        p = urlparse(abs_url)
        if not p.scheme.startswith("http"):
            continue
        # keep same host to avoid exploding
        if p.netloc and p.netloc != base_host:
            continue

        text = compact_whitespace(a.get_text(" ", strip=True))
        if len(text) < 4:
            continue
        if kw and (kw not in text):
            continue
        if abs_url in seen:
            continue
        seen.add(abs_url)
        results.append(
            DealCandidate(
                title=text[:300],
                url=abs_url,
                prefecture=prefecture,
                tags="store",
            )
        )
        if len(results) >= 30:
            break

    return results

