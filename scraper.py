from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .http_client import HttpClient
from .models import MatchDetail, MatchSummary, ScrapeResult
from .parsing import DEFAULT_BASE_URL, DEFAULT_TZ, parse_detail_page, parse_schedule_page
from .storage import JsonStore


class CrexScraper:
    def __init__(
        self,
        *,
        schedule_url: str = "https://crex.com/schedule",
        base_url: str = DEFAULT_BASE_URL,
        store: JsonStore | None = None,
        client: HttpClient | None = None,
    ) -> None:
        self.schedule_url = schedule_url
        self.base_url = base_url
        self.client = client or HttpClient()
        self.store = store or JsonStore(Path("data"))

    def fetch_schedule(self) -> list[MatchSummary]:
        response = self.client.get(self.schedule_url)
        return parse_schedule_page(response.text, response.url or self.base_url)

    def scrape_schedule(self) -> tuple[list[MatchSummary], ScrapeResult]:
        matches = self.fetch_schedule()
        scraped_at = datetime.now(DEFAULT_TZ)
        payload = {"source": "crex", "scraped_at": scraped_at, "matches": matches}
        changed, path = self.store.save_snapshot("schedule", "match-list", payload, scraped_at)
        return matches, ScrapeResult(changed=changed, path=str(path), match_id="match-list", scraped_at=scraped_at)

    def fetch_match_detail(self, url: str) -> MatchDetail:
        response = self.client.get(url)
        return parse_detail_page(response.text, response.url or url, self.base_url)

    def scrape_match(self, match: MatchSummary | str) -> tuple[MatchDetail, ScrapeResult]:
        url = match.url if isinstance(match, MatchSummary) else match
        detail = self.fetch_match_detail(url)
        changed, path = self.store.save_snapshot("matches", detail.match_id, detail, detail.scraped_at)
        return detail, ScrapeResult(changed=changed, path=str(path), match_id=detail.match_id, scraped_at=detail.scraped_at)
