"""schema.org Event reader for JSON-LD embedded in web pages."""
from __future__ import annotations

import re
from datetime import date

import extruct

from ..geo import lookup
from ..model import RawEvent

EVENT_TYPES = re.compile(r"Event$")


def _walk(node):
    if isinstance(node, list):
        for n in node:
            yield from _walk(n)
    elif isinstance(node, dict):
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(isinstance(t, str) and EVENT_TYPES.search(t) for t in types):
            yield node
        for key in ("@graph", "itemListElement", "item", "subEvent"):
            if key in node:
                yield from _walk(node[key])


def _town_from_address(addr) -> str | None:
    if isinstance(addr, dict):
        return addr.get("addressLocality")
    if isinstance(addr, str):
        for part in reversed([p.strip() for p in addr.split(",")]):
            if lookup(part):
                return part
    return None


def _text(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v or "").strip()


def read(source: dict, fetch, today: date) -> list[RawEvent]:
    html = fetch(source["url"])
    data = extruct.extract(html, base_url=source["url"], syntaxes=["json-ld"], uniform=True)
    out: list[RawEvent] = []
    for node in _walk(data.get("json-ld", [])):
        start = _text(node.get("startDate"))
        if not start:
            continue
        loc = node.get("location")
        loc = loc[0] if isinstance(loc, list) and loc else loc
        mode = str(node.get("eventAttendanceMode") or "")
        if "Online" in mode and "Mixed" not in mode or (isinstance(loc, dict) and loc.get("@type") == "VirtualLocation"):
            continue  # online-only
        venue = town = None
        if isinstance(loc, dict):
            venue = _text(loc.get("name")) or None
            addr = loc.get("address")
            town = _town_from_address(addr) or _town_from_address(venue)
            if not town and isinstance(addr, str) and addr.strip():
                town = addr.strip()  # unknown place: rules will drop it as outside the area
            elif not town and venue and "," in venue:
                town = venue
        all_day = len(start) == 10
        out.append(
            RawEvent(
                title=_text(node.get("name")),
                start=start,
                end=_text(node.get("endDate")) or None,
                all_day=all_day,
                venue=venue,
                town=town or source.get("town"),
                url=_text(node.get("url")) or source["url"],
                description=_text(node.get("description"))[:1000],
                source=source["name"],
            )
        )
    return [e for e in out if e.title and (e.end or e.start)[:10] >= today.isoformat()]
