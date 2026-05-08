from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .html_tools import normalize_lines, normalize_space, parse_text_and_links
from .models import MatchDetail, MatchSummary

SOURCE = "crex"
DEFAULT_BASE_URL = "https://crex.com"
DEFAULT_TZ = ZoneInfo("Asia/Kolkata")
MATCH_PATH_RE = re.compile(r"/cricket-live-score/[^?#]+")
MATCH_ID_RE = re.compile(r"-([A-Za-z0-9]+)(?:[/?#]?$)")
DATE_RE = re.compile(r"^[A-Z][a-z]{2},\s+\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}$")
TIME_RE = re.compile(r"\b(\d{1,2}:\d{2}\s*[AP]M)\b", re.I)
LIVE_WORDS = {"live", "stumps", "innings break", "lunch", "tea", "toss delayed"}
DONE_WORDS = {"won", "draw", "abandoned", "no result", "cancelled", "postponed"}


def parse_schedule_page(markup: str, base_url: str = DEFAULT_BASE_URL) -> list[MatchSummary]:
    text, links = parse_text_and_links(markup, base_url)
    date_by_link: dict[str, str | None] = {}
    current_date: str | None = None

    for line in text.splitlines():
        if DATE_RE.match(line):
            current_date = line
            continue
        for link in links:
            if link["text"] and link["text"] in line:
                date_by_link[link["url"]] = current_date

    summaries: list[MatchSummary] = []
    seen: set[str] = set()
    for link in links:
        url = link["url"]
        label = normalize_space(link["text"])
        if not MATCH_PATH_RE.search(url) or url in seen:
            continue
        seen.add(url)
        date_label = date_by_link.get(url) or infer_nearest_date(label, text)
        match_id = extract_match_id(url)
        status = infer_status(label)
        start_time = parse_start_time(date_label, label)
        teams = infer_teams(label)
        competition = infer_competition(label)
        summaries.append(
            MatchSummary(
                source=SOURCE,
                match_id=match_id,
                url=url,
                date_label=date_label,
                start_time=start_time,
                teams=teams,
                title=label,
                status=status,
                competition=competition,
                raw_text=label,
                scraped_at=datetime.now(DEFAULT_TZ),
            )
        )
    return summaries


def parse_detail_page(markup: str, url: str, base_url: str = DEFAULT_BASE_URL) -> MatchDetail:
    text, links = parse_text_and_links(markup, base_url)
    lines = text.splitlines()
    title = next((line.lstrip("# ").strip() for line in lines if line.startswith("# ")), None)
    if title is None:
        title = next((line for line in lines if " vs " in line.lower() or " v " in line.lower()), None)

    sections = split_sections(lines)
    tabs = {
        "match_info": parse_match_info(lines, sections),
        "squads": parse_squads(lines, sections, links),
        "live": parse_live(lines, sections),
        "scorecard": parse_scorecard(lines, sections),
    }
    return MatchDetail(
        source=SOURCE,
        match_id=extract_match_id(url),
        url=url,
        title=title,
        status=infer_status(text),
        scraped_at=datetime.now(DEFAULT_TZ),
        tabs=tabs,
        raw_sections={key: "\n".join(value) for key, value in sections.items()},
    )


def extract_match_id(url: str) -> str:
    match = MATCH_ID_RE.search(url.rstrip("/"))
    if match:
        return match.group(1)
    return re.sub(r"\W+", "-", url.rstrip("/")).strip("-")[-64:]


def infer_status(text: str) -> str:
    lowered = text.lower()
    if any(word in lowered for word in LIVE_WORDS):
        return "live"
    if any(word in lowered for word in DONE_WORDS):
        return "completed"
    if "yet to bat" in lowered or TIME_RE.search(text):
        return "scheduled"
    return "unknown"


def parse_start_time(date_label: str | None, text: str, tz: ZoneInfo = DEFAULT_TZ) -> datetime | None:
    if not date_label:
        return None
    time_match = TIME_RE.search(text)
    if not time_match:
        return None
    try:
        parsed = datetime.strptime(f"{date_label} {time_match.group(1).upper()}", "%a, %d %b %Y %I:%M %p")
    except ValueError:
        return None
    return parsed.replace(tzinfo=tz)


def infer_teams(text: str) -> list[str]:
    cleaned = TIME_RE.sub("", text)
    cleaned = re.sub(r"\b(?:Live|Yet to bat|Toss Delayed)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b\d+(?:st|nd|rd|th)?\s+(?:T20I?|ODI|Test)\b.*", "", cleaned, flags=re.I)
    parts = [normalize_space(part) for part in re.split(r"\s+vs\s+|\s+v\s+", cleaned, flags=re.I) if part.strip()]
    if len(parts) >= 2:
        return parts[:2]
    tokens = normalize_space(cleaned).split()
    if len(tokens) >= 2:
        return [tokens[0], tokens[-1]]
    return [normalize_space(cleaned)] if cleaned.strip() else []


def infer_competition(text: str) -> str | None:
    match = re.search(r"\b\d+(?:st|nd|rd|th)?\s+(?:T20I?|ODI|Test)\s*,\s*([^,]+(?:\s+\d{4}(?:-\d{2})?)?)", text, re.I)
    return normalize_space(match.group(1)) if match else None


def infer_nearest_date(label: str, page_text: str) -> str | None:
    before = page_text.split(label, 1)[0]
    dates = [line for line in before.splitlines() if DATE_RE.match(line)]
    return dates[-1] if dates else None


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    section_names = {
        "match_info": ("match info", "weather", "pitch", "venue", "umpire", "referee"),
        "squads": ("squads", "playing xi", "bench"),
        "live": ("summary", "commentary", "over "),
        "scorecard": ("scorecard", "fall of wickets", "partnership"),
    }
    sections = {key: [] for key in section_names}
    active = "match_info"
    for line in lines:
        lowered = line.lower().strip("# ")
        for key, names in section_names.items():
            if any(name in lowered for name in names):
                active = key
                break
        sections[active].append(line)
    return sections


def parse_match_info(lines: list[str], sections: dict[str, list[str]]) -> dict[str, object]:
    info_lines = sections.get("match_info", lines)
    schedule_line = next((line for line in info_lines if TIME_RE.search(line)), None)
    schedule_idx = info_lines.index(schedule_line) if schedule_line in info_lines else -1
    venue_candidates = info_lines[schedule_idx + 1 :] if schedule_idx >= 0 else info_lines
    venue = next((line for line in venue_candidates if looks_like_venue(line)), None)
    broadcast = None
    if venue and venue in info_lines:
        idx = info_lines.index(venue)
        if idx + 1 < len(info_lines):
            broadcast = info_lines[idx + 1]
    return compact_dict(
        {
            "schedule_text": schedule_line,
            "venue": venue,
            "broadcast": broadcast,
            "weather": lines_after_heading(info_lines, "Weather", 8),
            "venue_stats": lines_after_heading(info_lines, "Venue Stats", 20),
            "officials": extract_officials(info_lines),
        }
    )


def parse_squads(lines: list[str], sections: dict[str, list[str]], links: list[dict[str, str]]) -> dict[str, object]:
    squad_links = [
        {"name": link["text"], "url": link["url"]}
        for link in links
        if not MATCH_PATH_RE.search(link["url"]) and looks_like_player(link["text"])
    ]
    return {
        "players": dedupe_dicts(squad_links, "name"),
        "raw": normalize_lines("\n".join(sections.get("squads", []))),
    }


def parse_live(lines: list[str], sections: dict[str, list[str]]) -> dict[str, object]:
    live_lines = sections.get("live", [])
    return {
        "summary": live_lines[:30],
        "commentary": extract_commentary(live_lines),
        "raw": normalize_lines("\n".join(live_lines)),
    }


def parse_scorecard(lines: list[str], sections: dict[str, list[str]]) -> dict[str, object]:
    score_lines = sections.get("scorecard", [])
    return {
        "innings": extract_innings(score_lines or lines),
        "raw": normalize_lines("\n".join(score_lines)),
    }


def looks_like_player(text: str) -> bool:
    lowered = text.lower()
    if any(word in lowered for word in {"about", "privacy", "terms", "fixtures"}):
        return False
    return bool(re.search(r"\b(Batter|Bowler|All Rounder|WK|Captain|All-rounder)\b", text, re.I))


def looks_like_venue(text: str) -> bool:
    lowered = text.lower()
    if TIME_RE.search(text):
        return False
    venue_words = ("stadium", "ground", "oval", "park", "arena", "cricket club", "lucknow")
    return "," in text and any(word in lowered for word in venue_words)


def lines_after_heading(lines: list[str], heading: str, limit: int) -> list[str]:
    for idx, line in enumerate(lines):
        if heading.lower() in line.lower():
            return lines[idx + 1 : idx + 1 + limit]
    return []


def extract_officials(lines: list[str]) -> dict[str, str]:
    officials: dict[str, str] = {}
    for idx, line in enumerate(lines[:-1]):
        lowered = line.lower().strip("# ")
        if "umpire" in lowered or "referee" in lowered:
            officials[lowered.replace(" ", "_")] = lines[idx + 1]
    return officials


def extract_commentary(lines: list[str]) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for idx, line in enumerate(lines):
        if re.match(r"^\d{1,2}\.\d$", line) and idx + 2 < len(lines):
            entries.append({"ball": line, "event": lines[idx + 1], "description": lines[idx + 2]})
    return entries


def extract_innings(lines: list[str]) -> list[dict[str, object]]:
    innings: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    for line in lines:
        if re.search(r"\b\d{1,3}/\d{1,2}\b|\b\d{1,3}-\d{1,2}\b", line):
            if current:
                innings.append(current)
            current = {"score": line, "rows": []}
        elif current is not None:
            current["rows"].append(line)
    if current:
        innings.append(current)
    return innings


def dedupe_dicts(items: list[dict[str, str]], key: str) -> list[dict[str, str]]:
    seen: set[str] = set()
    result: list[dict[str, str]] = []
    for item in items:
        value = item[key]
        if value not in seen:
            seen.add(value)
            result.append(item)
    return result


def compact_dict(data: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in data.items() if value not in (None, [], {})}
