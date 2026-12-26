"""iCal feed reader (expands repeating events)."""
from __future__ import annotations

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
            if stop == start:
                stop = None
        location = str(comp.get("LOCATION") or "") or None
        venue = location.split(",")[0].strip() if location else None
        out.append(
            RawEvent(
                title=str(comp.get("SUMMARY") or "").strip(),
                start=start,
                end=stop,
                all_day=all_day,
                venue=venue,
                town=source.get("town"),
                url=str(comp.get("URL") or "") or source.get("url"),
                description=str(comp.get("DESCRIPTION") or "")[:1000],
                source=source["name"],
            )
        )
    return [e for e in out if e.title]
