from __future__ import annotations

from bs4 import BeautifulSoup

from app.scrapers.base import DealCandidate
from app.scrapers.http import fetch_html
from app.utils import compact_whitespace


def scrape_yahoo_search(url: str, *, keyword: str = "", prefecture: str | None = None) -> list[DealCandidate]:
    """
    MVP: Parse a Yahoo Shopping search/list page, extracting visible links.
    DOM may change; keep this resilient and low-expectation.
    """
    html = fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    kw = keyword.strip()
    results: list[DealCandidate] = []

    for a in soup.select("a[href]"):
        href = a.get("href") or ""
        text = compact_whitespace(a.get_text(" ", strip=True))
        if not href.startswith("http"):
            continue
        if "shopping.yahoo.co.jp" not in href and "store.shopping.yahoo.co.jp" not in href:
            continue
        if len(text) < 6:
            continue
        if kw and (kw not in text):
            continue
        results.append(
            DealCandidate(
                title=text[:300],
                url=href,
                summary="",
                prefecture=prefecture,
                tags="yahoo",
            )
        )
        if len(results) >= 30:
            break

    return results

