"""Communico library calendar reader (adult programs only)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from urllib.parse import quote

from ..model import RawEvent

DAYS = 120
CHUNK = 30
KIDS_AGES = {"baby / toddler", "preschool", "grade school", "kids", "children"}


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    base = source["params"]["base"].rstrip("/")
    out: list[RawEvent] = []
    seen: set[str] = set()
    for offset in range(0, DAYS, CHUNK):
        day = today + timedelta(days=offset)
        req = json.dumps({"private": False, "date": day.isoformat(), "days": CHUNK})
        for ev in json.loads(fetch(f"{base}/eeventcaldata?event_type=0&req={quote(req)}")):
            ages = {a.strip().lower() for a in ev.get("agesArray") or []}
            if "adult" not in ages or ages & KIDS_AGES or ev.get("id") in seen:
                continue
            seen.add(ev.get("id"))
            start = (ev.get("raw_start_time") or "").replace(" ", "T")
            end = (ev.get("raw_end_time") or "").replace(" ", "T") or None
            if not start:
                continue
            out.append(RawEvent(
                title=(ev.get("title") or "").strip().rstrip("*").strip(),
                start=start,
                end=end,
                venue=(ev.get("location") or ev.get("venue_name") or "").strip() or None,
                town=source.get("town"),
                url=ev.get("url"),
                description=(ev.get("description") or "")[:500],
                source=source["name"],
                category_hint="Talks & Classes",
            ))
    return [e for e in out if e.title]
