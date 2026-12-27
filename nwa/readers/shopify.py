"""Shopify store 'class' products (e.g. a kitchen shop's public cooking classes).

Each product is one class; its description starts with the date and time, e.g.
"WEDNESDAY, JANUARY 6, 2027 | 6:30 PM". Only classes with seats left are kept.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from urllib.parse import urlparse

from dateutil import parser as dtparser

from ..model import RawEvent

DATE_RE = re.compile(r"([A-Z][a-z]+day,?\s+)?([A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4})(?:\s*[|@–-]\s*(\d{1,2}(?::\d{2})?\s*[AaPp]\.?[Mm]\.?))?",
                     re.I)
TITLE_TAIL = re.compile(r"(,\s*\d{1,2}(?::\d{2})?\s*[AaPp][Mm])?\s*[-–]\s*[A-Z][a-z]+\s+\d{1,2}(st|nd|rd|th)?\s*$")


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    data = json.loads(fetch(source["url"].rstrip("/") + "/products.json?limit=250"))
    u = urlparse(source["url"])
    out: list[RawEvent] = []
    for p in data.get("products", []):
        if not any(v.get("available") for v in p.get("variants", [])):
            continue
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p.get("body_html") or ""))).strip()
        m = DATE_RE.search(text[:200])
        if not m:
            continue
        try:
            d = dtparser.parse(m.group(2)).date()
        except (ValueError, OverflowError):
            continue
        if d < today:
            continue
        start = d.isoformat()
        if m.group(3):
            t = dtparser.parse(m.group(3).replace(".", ""))
            start = f"{start}T{t.strftime('%H:%M:%S')}"
        out.append(RawEvent(
            title=TITLE_TAIL.sub("", p.get("title", "")).strip(),
            start=start,
            all_day=not m.group(3),
            venue=source.get("venue_name"),
            town=source.get("town"),
            url=f"{u.scheme}://{u.netloc}/products/{p.get('handle')}",
            description=text[:400],
            source=source["name"],
            category_hint="Talks & Classes",
        ))
    return out
