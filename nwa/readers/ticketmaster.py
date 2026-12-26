"""Ticketmaster Discovery API reader."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from urllib.parse import urlencode

from . import ReaderError
from ..model import RawEvent

BASE = "https://app.ticketmaster.com/discovery/v2/events.json"
WINDOW_DAYS = 180
PAGE_SIZE = 200
MAX_ITEMS = 1000


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    key = os.environ.get("TICKETMASTER_API_KEY")
    if not key:
        raise ReaderError("TICKETMASTER_API_KEY is not set")
    params = source.get("params", {})
    out: list[RawEvent] = []
    page = 0
    while True:
        q = {
            "apikey": key,
            "latlong": params.get("latlong", ""),
            "radius": params.get("radius", 40),
            "unit": "miles",
            "startDateTime": f"{today.isoformat()}T00:00:00Z",
            "endDateTime": f"{(today + timedelta(days=WINDOW_DAYS)).isoformat()}T23:59:59Z",
            "size": PAGE_SIZE,
            "page": page,
            "sort": "date,asc",
        }
        data = json.loads(fetch(f"{BASE}?{urlencode(q)}"))
        for ev in data.get("_embedded", {}).get("events", []):
            out.append(_to_raw(ev, source["name"]))
        info = data.get("page", {})
        page += 1
        if page >= info.get("totalPages", 0) or PAGE_SIZE * page >= MAX_ITEMS:
            break
    return [e for e in out if e is not None]


def _to_raw(ev: dict, source_name: str) -> RawEvent | None:
    start = ev.get("dates", {}).get("start", {})
    local_date = start.get("localDate")
    if not local_date or start.get("dateTBD") or start.get("dateTBA"):
        return None
    local_time = start.get("localTime")
    venues = ev.get("_embedded", {}).get("venues", [{}])
    venue = venues[0] if venues else {}
    seg = (ev.get("classifications") or [{}])[0].get("segment", {}).get("name")
    return RawEvent(
        title=ev.get("name", "").strip(),
        start=f"{local_date}T{local_time}" if local_time else local_date,
        all_day=not local_time,
        venue=venue.get("name"),
        town=(venue.get("city") or {}).get("name"),
        url=ev.get("url"),
        description=(ev.get("info") or "")[:1000],
        source=source_name,
        category_hint=seg,
    )
