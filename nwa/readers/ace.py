"""Walton Arts Center (ACE calendar API) reader."""
from __future__ import annotations

import json
from datetime import date, timedelta
from urllib.parse import urljoin

from ..model import RawEvent

WINDOW_DAYS = 180
VENUE = "Walton Arts Center"


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    end = today + timedelta(days=WINDOW_DAYS)
    url = f"{source['url']}?startDate={today.isoformat()}&endDate={end.isoformat()}"
    out = []
    for ev in json.loads(fetch(url)):
        start = ev.get("eventDate")
        if not start or start[:10] < today.isoformat():
            continue
        link = ev.get("detailsLink") or ev.get("buyTicketsLink")
        out.append(RawEvent(
            title=(ev.get("name") or "").strip(),
            start=start,
            venue=source.get("venue_name", VENUE),
            town=source.get("town"),
            url=urljoin(source["url"], link) if link else source["url"],
            description=", ".join(ev.get("seriesNames") or []),
            source=source["name"],
        ))
    return [e for e in out if e.title]
