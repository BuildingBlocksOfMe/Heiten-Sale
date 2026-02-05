from __future__ import annotations

from app.scrapers.base import DealCandidate
from app.scrapers.store_site import scrape_store_site


def scrape_sns(url: str, *, keyword: str = "", prefecture: str | None = None) -> list[DealCandidate]:
    """
    MVP: SNS scraping is fragile; treat as a simple page link extractor.
    """
    return scrape_store_site(url, keyword=keyword, prefecture=prefecture)

