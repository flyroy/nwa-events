"""Accrisoft Freedom event calendars (e.g. the Rogers-Lowell Area Chamber of Commerce).

The list page shows titles and dates but no places, so each event's own page is read
for its time, location and the organizer's link.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from ..model import RawEvent

log = logging.getLogger(__name__)

EVENT_LINK = re.compile(r"(?:^|/)events/\d{4}/\d{2}/\d{2}/[^/]+/[^/?#]+/?$")
DATE_RANGE = re.compile(
    r"^(?P<m1>[A-Za-z]+)\s+(?P<d1>\d{1,2})(?:,\s*(?P<y1>\d{4}))?"
    r"(?:\s*-\s*(?:(?P<m2>[A-Za-z]+)\s+)?(?P<d2>\d{1,2}))?,\s*(?P<y2>\d{4})$")
TIME_RANGE = re.compile(r"(\d{1,2}:\d{2}\s*[ap]m)(?:\s*-\s*(\d{1,2}:\d{2}\s*[ap]m))?", re.I)
LOCATION_NAME = re.compile(r"<!--if (.*?)>")


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _day(month: str, day: str, year: str) -> date:
    return datetime.strptime(f"{month[:3]} {day} {year}", "%b %d %Y").date()


def _at(d: date, t: str | None) -> str:
    if not t:
        return d.isoformat()
    clock = datetime.strptime(re.sub(r"\s+", "", t).upper(), "%I:%M%p").time()
    return datetime.combine(d, clock).strftime("%Y-%m-%dT%H:%M:%S")


def _parse_detail(html: str, page_url: str, source: dict) -> RawEvent | None:
    soup = BeautifulSoup(html, "lxml")
    box = soup.select_one(".eventsModule.moduleDetail") or soup
    title = _text(box.find("h1")) or _text(box.find("h2"))
    m = DATE_RANGE.match(_text(box.select_one(".date")))
    if not title or not m:
        return None
    first = _day(m["m1"], m["d1"], m["y1"] or m["y2"])
    last = _day(m["m2"] or m["m1"], m["d2"], m["y2"]) if m["d2"] else None
    times = TIME_RANGE.search(_text(box.select_one(".time")))
    t1, t2 = (times.group(1), times.group(2)) if times else (None, None)
    start = _at(first, t1)
    if last and last != first:
        end = _at(last, t2 or t1) if t1 else last.isoformat()
    else:
        end = _at(first, t2) if t2 else None

    venue = None
    loc = LOCATION_NAME.search(str(box.select_one(".location") or ""))
    if loc:
        venue = loc.group(1).strip() or None
    town = None
    addr = box.select_one(".location .address a")
    if addr:
        lines = [s.strip() for s in addr.get_text("\n").split("\n") if s.strip()]
        venue = venue or (lines[0] if lines else None)
        town = ((parse_qs(urlparse(addr.get("href", "")).query).get("city") or [""])[0]).strip() or None
    site = box.select_one(".website a")
    return RawEvent(
        title=title,
        start=start,
        end=end,
        all_day=t1 is None,
        venue=venue,
        town=town or source.get("town"),
        url=(site.get("href") if site and site.get("href", "").startswith("http") else page_url),
        description=_text(box.select_one(".description"))[:500],
        source=source["name"],
    )


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    soup = BeautifulSoup(fetch(source["url"]), "lxml")
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        url = urljoin(source["url"], a["href"])
        if EVENT_LINK.search(urlparse(url).path) and url not in links:
            links.append(url)
    if not links:
        log.warning("%s: no event links on list page", source["name"])
    out: list[RawEvent] = []
    for url in links:
        try:
            ev = _parse_detail(fetch(url), url, source)
        except Exception as exc:  # one broken event page shouldn't cost the source its week
            log.warning("%s: could not read %s: %s", source["name"], url, exc)
            continue
        if ev and (ev.end or ev.start)[:10] >= today.isoformat():
            out.append(ev)
    return out
