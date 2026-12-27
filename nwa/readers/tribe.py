"""The Events Calendar (WordPress) REST reader: /wp-json/tribe/events/v1/events."""
from __future__ import annotations

import html
import json
import re
from datetime import date, timedelta
from urllib.parse import urlencode, urlparse

from ..model import RawEvent

WINDOW_DAYS = 180
PER_PAGE = 50
MAX_PAGES = 10


def _clean(s) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    u = urlparse(source["url"])
    base = f"{u.scheme}://{u.netloc}/wp-json/tribe/events/v1/events"
    out: list[RawEvent] = []
    for page in range(1, MAX_PAGES + 1):
        q = {"start_date": today.isoformat(), "end_date": (today + timedelta(days=WINDOW_DAYS)).isoformat(),
             "per_page": PER_PAGE, "page": page}
        data = json.loads(fetch(f"{base}?{urlencode(q)}"))
        for ev in data.get("events", []):
            start, end = ev.get("start_date", ""), ev.get("end_date")
            all_day = bool(ev.get("all_day"))
            if not start or (end or start)[:10] < today.isoformat():
                continue
            venue = ev.get("venue") if isinstance(ev.get("venue"), dict) else {}
            out.append(RawEvent(
                title=_clean(ev.get("title")),
                start=start[:10] if all_day else start.replace(" ", "T"),
                end=(end[:10] if all_day else end.replace(" ", "T")) if end else None,
                all_day=all_day,
                venue=_clean(venue.get("venue")) or None,
                town=_clean(venue.get("city")) or source.get("town"),
                url=ev.get("url") or source["url"],
                description=_clean(ev.get("description"))[:500],
                source=source["name"],
            ))
        if page >= int(data.get("total_pages") or 1):
            break
    return [e for e in out if e.title]
