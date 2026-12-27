"""iCal feed reader (expands repeating events)."""
from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta

import icalendar
import recurring_ical_events

from ..model import CHI, RawEvent

WINDOW_DAYS = 180


def _iso(v) -> tuple[str, bool]:
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=CHI)
        return v.astimezone(CHI).strftime("%Y-%m-%dT%H:%M:%S"), False
    return v.isoformat(), True


def _venue(location) -> str | None:
    """City (CivicPlus) feeds give "<p>Room</p> - street address", "-" or a paragraph of notes."""
    text = html.unescape(re.sub(r"<[^>]+>", "", str(location or "")))
    name = re.split(r"(?:^|\s)-(?:\s|$)", text)[0].strip()
    if len(name) > 80:  # a paragraph of notes, not a place
        return None
    return name.split(",")[0].strip() or None


def _url(comp, source: dict) -> str | None:
    url = str(comp.get("URL") or "")
    if url.startswith("http"):
        return url
    link = re.search(r"https?://\S+", str(comp.get("DESCRIPTION") or "")) if url else None
    return link.group(0) if link else source.get("page") or source.get("url")


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    cal = icalendar.Calendar.from_ical(fetch(source["url"]))
    end = today + timedelta(days=WINDOW_DAYS)
    out: list[RawEvent] = []
    for comp in recurring_ical_events.of(cal).between(today, end):
        start, all_day = _iso(comp.decoded("DTSTART"))
        stop = None
        if comp.get("DTEND") is not None:
            end_val = comp.decoded("DTEND")
            if all_day and not isinstance(end_val, datetime):
                end_val = end_val - timedelta(days=1)  # iCal all-day DTEND is the day after
            stop, _ = _iso(end_val)
            if stop == start or (not all_day and stop.endswith("T23:59:00")):  # no real end given
                stop = None
        out.append(
            RawEvent(
                title=str(comp.get("SUMMARY") or "").strip(),
                start=start,
                end=stop,
                all_day=all_day,
                venue=_venue(comp.get("LOCATION")),
                town=source.get("town"),
                url=_url(comp, source),
                description=str(comp.get("DESCRIPTION") or "")[:1000],
                source=source["name"],
                category_hint=source.get("category"),
            )
        )
    return [e for e in out if e.title]
