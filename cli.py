from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .http_client import HttpClient
from .scheduler import MatchMonitor, MonitorConfig
from .scraper import CrexScraper
from .storage import JsonStore, to_jsonable


def add_common_options(parser: argparse.ArgumentParser, *, suppress_defaults: bool = False) -> None:
    default = argparse.SUPPRESS if suppress_defaults else None
    parser.add_argument("--schedule-url", default=default or "https://crex.com/schedule")
    parser.add_argument("--data-dir", default=default or "data")
    parser.add_argument("--timeout", type=float, default=default or 20.0)
    parser.add_argument("--min-delay", type=float, default=default or 0.4)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scrape and monitor cricket match schedules.")
    add_common_options(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    scrape_schedule = sub.add_parser("scrape-schedule", help="Scrape the schedule once.")
    add_common_options(scrape_schedule, suppress_defaults=True)

    match = sub.add_parser("scrape-match", help="Scrape one match detail page once.")
    add_common_options(match, suppress_defaults=True)
    match.add_argument("url")

    monitor = sub.add_parser("monitor", help="Continuously monitor schedule and trigger live match jobs.")
    add_common_options(monitor, suppress_defaults=True)
    monitor.add_argument("--schedule-interval", type=int, default=600)
    monitor.add_argument("--live-interval", type=int, default=30)
    monitor.add_argument("--start-grace-minutes", type=int, default=20)
    monitor.add_argument("--stop-after-hours", type=int, default=12)
    monitor.add_argument("--max-workers", type=int, default=4)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    scraper = CrexScraper(
        schedule_url=args.schedule_url,
        store=JsonStore(Path(args.data_dir)),
        client=HttpClient(timeout=args.timeout, min_delay=args.min_delay),
    )

    if args.command == "scrape-schedule":
        matches, result = scraper.scrape_schedule()
        print(json.dumps({"result": to_jsonable(result), "matches": [m.to_dict() for m in matches]}, indent=2))
        return 0

    if args.command == "scrape-match":
        detail, result = scraper.scrape_match(args.url)
        print(json.dumps({"result": to_jsonable(result), "detail": detail.to_dict()}, indent=2))
        return 0

    if args.command == "monitor":
        config = MonitorConfig(
            schedule_interval_seconds=args.schedule_interval,
            live_interval_seconds=args.live_interval,
            start_grace_minutes=args.start_grace_minutes,
            stop_after_hours=args.stop_after_hours,
            max_workers=args.max_workers,
        )
        MatchMonitor(scraper, config).run_forever()
        return 0

    raise AssertionError(f"unhandled command {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
