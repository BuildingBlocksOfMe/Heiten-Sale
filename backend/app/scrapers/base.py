from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class DealCandidate:
    title: str
    url: str
    summary: str = ""
    image_url: str | None = None
    prefecture: str | None = None
    tags: str = ""
    end_at: datetime | None = None

