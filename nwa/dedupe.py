"""Merge the same event found on several calendars."""
from __future__ import annotations

from collections import defaultdict

from rapidfuzz import fuzz

from .model import Event, norm_text

TITLE_THRESHOLD = 80
_STOP = {"the", "at", "a", "an", "and", "of", "presents", "live"}


def _title_key(t: str) -> str:
    return " ".join(w for w in norm_text(t).split() if w not in _STOP)


def _same_place(a: Event, b: Event) -> bool:
    va, vb = norm_text(a.venue), norm_text(b.venue)
    if va and vb:
        return va == vb or fuzz.token_set_ratio(va, vb) >= 85
    return norm_text(a.town) == norm_text(b.town)


def _is_dup(a: Event, b: Event) -> bool:
    return (a.kind == b.kind
            and _same_place(a, b)
            and fuzz.token_set_ratio(_title_key(a.title), _title_key(b.title)) >= TITLE_THRESHOLD)


def _is_tm(source: str) -> bool:
    return source.startswith("tm-") or source.startswith("ticketmaster")


def _combine(group: list[Event], venue_sources: set[str]) -> Event:
    primary = next((e for e in group if set(e.sources) & venue_sources), None) \
        or next((e for e in group if not all(_is_tm(s) for s in e.sources)), group[0])
    if primary.all_day:
        timed = next((e for e in group if not e.all_day), None)
        if timed:
            primary.start = timed.start
            primary.all_day = False
    if not primary.venue:
        primary.venue = next((e.venue for e in group if e.venue), None)
    if not primary.end:
        primary.end = next((e.end for e in group if e.end), None)
    primary.sources = sorted({s for e in group for s in e.sources})
    return primary


def merge(events: list[Event], venue_sources: set[str]) -> list[Event]:
    by_day: dict[str, list[Event]] = defaultdict(list)
    for e in events:
        by_day[e.start.date().isoformat()].append(e)
    out: list[Event] = []
    for day_events in by_day.values():
        groups: list[list[Event]] = []
        for e in day_events:
            for g in groups:
                if any(_is_dup(e, x) for x in g):
                    g.append(e)
                    break
            else:
                groups.append([e])
        out.extend(_combine(g, venue_sources) for g in groups)
    out.sort(key=lambda e: e.start)
    return out
