"""Imperisoft class-registration pages (e.g. Eureka Springs School of the Arts workshops)."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime

from .ai_extract import page_text
from ..model import RawEvent

log = logging.getLogger(__name__)

BLOCK = re.compile(
    r"(?P<title>[^|]{3,140}?)\s+Workshop \|\s*(?P<status>\w+).*?"
    r"Date : (?P<d1>\d{1,2}/\d{1,2}/\d{4})(?:\s*-\s*(?P<d2>\d{1,2}/\d{1,2}/\d{4}))?.*?"
    r"(?:Room : (?P<room>.*?) )?Time : (?P<t1>\d{1,2}:\d{2} [AP]M)\s*-\s*(?P<t2>\d{1,2}:\d{2} [AP]M)",
    re.S)


def _iso(d: str, t: str) -> str:
    return datetime.strptime(f"{d} {t}", "%m/%d/%Y %I:%M %p").strftime("%Y-%m-%dT%H:%M:%S")


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    text = re.sub(r"\s+", " ", page_text(fetch(source["url"])))
    out: list[RawEvent] = []
    for chunk in text.split("Begin Registration"):
        chunk = chunk.split(" Clear ")[-1]
        m = BLOCK.search(chunk)
        if not m:
            continue
        start = _iso(m["d1"], m["t1"])
        if start[:10] < today.isoformat():
            continue
        out.append(RawEvent(
            title=m["title"].strip(),
            start=start,
            end=_iso(m["d2"], m["t2"]) if m["d2"] else None,
            venue=(m["room"] or "").strip() or None,
            town=source.get("town"),
            url=source["url"],
            description=f"Workshop ({m['status']})",
            source=source["name"],
            category_hint="Talks & Classes",
        ))
    if not out and "Workshop |" not in text:
        log.warning("%s: no workshop listings in page; page starts: %.300r", source["name"], text[:300])
    return out
