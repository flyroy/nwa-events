"""AI reader for event pages with no structured data."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from .. import ai
from ..model import RawEvent, parse_local

MAX_CHARS = 60_000
MAX_AHEAD_DAYS = 400
NO_YEAR_AHEAD_DAYS = 330  # beyond this, the page must show the year
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]


def page_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "noscript", "svg", "header"]):
        tag.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()[:MAX_CHARS]


def date_on_page(text: str, start: datetime) -> bool:
    t = text.lower()
    m, d, y = start.month, start.day, start.year
    full = MONTHS[m - 1]
    abbr = full[:3]
    day = rf"0?{d}(?:st|nd|rd|th)?(?!\d)"
    patterns = [
        rf"\b(?:{full}|{abbr}\.?|sept\.?)\s+{day}" if m == 9 else rf"\b(?:{full}|{abbr}\.?)\s+{day}",
        rf"(?<!\d)0?{d}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:{full}|{abbr})\b",
        rf"(?<![\d/]){m:d}/{d:d}(?:/(?:{y}|{y % 100:02d}))?(?![\d])",
        rf"(?<![\d/])0{m}/0?{d}(?![\d])" if m < 10 else r"$^",
        rf"{y}-{m:02d}-{d:02d}",
        # last day of a range written once with its month: "Feb. 12-13", "March 5 – 7"
        rf"\b(?:{full}|{abbr}\.?)\s+\d{{1,2}}(?:st|nd|rd|th)?\s*[-–—]\s*{day}",
    ]
    return any(re.search(p, t) for p in patterns)


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    text = page_text(fetch(source["url"]))
    out: list[RawEvent] = []
    only = str(source.get("only_venue") or "").lower()
    for item in ai.extract_events(text, source["name"], today):
        if only and only not in str(item.get("venue") or "").lower():
            continue  # a venue page's sidebar can advertise events elsewhere
        try:
            start, all_day = parse_local(str(item["start"]))
        except (ValueError, OverflowError):
            continue
        ahead = (start.date() - today).days
        if ahead < 0 or ahead > MAX_AHEAD_DAYS or not date_on_page(text, start):
            continue
        if ahead > NO_YEAR_AHEAD_DAYS and str(start.year) not in text:
            continue
        end = item.get("end")
        if end:
            try:
                end_dt, _ = parse_local(str(end))
                if end_dt.date() != start.date() and not date_on_page(text, end_dt):
                    end = None
            except (ValueError, OverflowError):
                end = None
        out.append(
            RawEvent(
                title=str(item["title"]).strip(),
                start=str(item["start"]),
                end=str(end) if end else None,
                all_day=bool(item.get("all_day")) or all_day,
                venue=item.get("venue") or None,
                town=item.get("town") or source.get("town"),
                url=item.get("url") or source["url"],
                description=str(item.get("description") or "")[:500],
                source=source["name"],
            )
        )
    return out
