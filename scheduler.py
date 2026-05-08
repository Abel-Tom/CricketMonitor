from __future__ import annotations

import logging
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import MatchSummary
from .parsing import DEFAULT_TZ
from .scraper import CrexScraper

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class MonitorConfig:
    schedule_interval_seconds: int = 600
    live_interval_seconds: int = 30
    start_grace_minutes: int = 20
    stop_after_hours: int = 12
    max_workers: int = 4


class MatchMonitor:
    def __init__(self, scraper: CrexScraper, config: MonitorConfig | None = None) -> None:
        self.scraper = scraper
        self.config = config or MonitorConfig()
        self._stop = threading.Event()
        self._running_matches: set[str] = set()
        self._lock = threading.Lock()

    def run_forever(self) -> None:
        install_signal_handlers(self.stop)
        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            while not self._stop.is_set():
                try:
                    matches, result = self.scraper.scrape_schedule()
                    LOGGER.info("schedule scraped: %s matches, changed=%s", len(matches), result.changed)
                    now = datetime.now(DEFAULT_TZ)
                    for match in matches:
                        if self.should_start_live_job(match, now):
                            with self._lock:
                                if match.match_id in self._running_matches:
                                    continue
                                self._running_matches.add(match.match_id)
                            executor.submit(self._live_job, match)
                    self._stop.wait(self.config.schedule_interval_seconds)
                except Exception:
                    LOGGER.exception("schedule polling failed")
                    self._stop.wait(min(self.config.schedule_interval_seconds, 60))

    def stop(self, *_args: object) -> None:
        self._stop.set()

    def should_start_live_job(self, match: MatchSummary, now: datetime | None = None) -> bool:
        now = now or datetime.now(DEFAULT_TZ)
        if match.status == "live":
            return True
        if not match.start_time:
            return False
        starts_at = match.start_time - timedelta(minutes=self.config.start_grace_minutes)
        ends_at = match.start_time + timedelta(hours=self.config.stop_after_hours)
        return starts_at <= now <= ends_at and match.status in {"scheduled", "unknown"}

    def _live_job(self, match: MatchSummary) -> None:
        LOGGER.info("starting live scrape job for %s", match.match_id)
        deadline = (match.start_time or datetime.now(DEFAULT_TZ)) + timedelta(hours=self.config.stop_after_hours)
        try:
            while not self._stop.is_set() and datetime.now(DEFAULT_TZ) <= deadline:
                try:
                    detail, result = self.scraper.scrape_match(match)
                    LOGGER.info("match %s scraped: status=%s changed=%s", match.match_id, detail.status, result.changed)
                    if detail.status == "completed":
                        break
                except Exception:
                    LOGGER.exception("match polling failed for %s", match.match_id)
                self._stop.wait(self.config.live_interval_seconds)
        finally:
            with self._lock:
                self._running_matches.discard(match.match_id)
            LOGGER.info("live scrape job finished for %s", match.match_id)


def install_signal_handlers(stop_callback) -> None:
    if threading.current_thread() is not threading.main_thread():
        return
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda *_args: stop_callback())
        except ValueError:
            pass
