from __future__ import annotations

import gzip
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


class FetchError(RuntimeError):
    pass


@dataclass(slots=True)
class HttpResponse:
    url: str
    status: int
    text: str
    headers: dict[str, str]


class HttpClient:
    def __init__(
        self,
        *,
        timeout: float = 20.0,
        min_delay: float = 0.4,
        max_retries: int = 3,
        user_agent: str = "cricket-schedule-monitor/0.1 (+respectful polling)",
    ) -> None:
        self.timeout = timeout
        self.min_delay = min_delay
        self.max_retries = max_retries
        self.user_agent = user_agent
        self._last_fetch = 0.0

    def get(self, url: str) -> HttpResponse:
        self._throttle()
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip",
        }
        request = urllib.request.Request(url, headers=headers)
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                    if response.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    charset = response.headers.get_content_charset() or "utf-8"
                    return HttpResponse(
                        url=response.geturl(),
                        status=response.status,
                        text=body.decode(charset, errors="replace"),
                        headers=dict(response.headers.items()),
                    )
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code in {403, 404}:
                    break
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = exc

            if attempt < self.max_retries:
                time.sleep((2**attempt) + random.uniform(0, 0.25))

        raise FetchError(f"failed to fetch {url}: {last_error}")

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_fetch
        if elapsed < self.min_delay:
            time.sleep(self.min_delay - elapsed)
        self._last_fetch = time.monotonic()
