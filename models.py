from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class MatchSummary:
    source: str
    match_id: str
    url: str
    date_label: str | None
    start_time: datetime | None
    teams: list[str]
    title: str
    status: str
    competition: str | None = None
    raw_text: str = ""
    scraped_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["start_time"] = self.start_time.isoformat() if self.start_time else None
        data["scraped_at"] = self.scraped_at.isoformat() if self.scraped_at else None
        return data


@dataclass(slots=True)
class MatchDetail:
    source: str
    match_id: str
    url: str
    title: str | None
    status: str | None
    scraped_at: datetime
    tabs: dict[str, Any] = field(default_factory=dict)
    raw_sections: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["scraped_at"] = self.scraped_at.isoformat()
        return data


@dataclass(slots=True)
class ScrapeResult:
    changed: bool
    path: str
    match_id: str
    scraped_at: datetime
