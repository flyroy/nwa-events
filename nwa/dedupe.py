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


TIME_SLACK_MIN = 30


def _times_close(a: Event, b: Event) -> bool:
    if a.all_day or b.all_day:
        return True
    return abs((a.start - b.start).total_seconds()) <= TIME_SLACK_MIN * 60


def _same_title(a: Event, b: Event) -> bool:
    ka, kb = _title_key(a.title), _title_key(b.title)
    if a.category == b.category == "City Meetings":  # "... Commission Meeting" names look alike
        return ka == kb
    return fuzz.token_set_ratio(ka, kb) >= TITLE_THRESHOLD


def _roundup_pair(a: Event, b: Event, roundups: set[str]) -> bool:
    """A round-up site's headline for something the organizer also lists: same named venue, same day."""
    one_only = (set(a.sources) <= roundups) != (set(b.sources) <= roundups)
    return bool(one_only and norm_text(a.venue) and norm_text(b.venue))


def _place_match(a: Event, b: Event, aggregators: set[str]) -> bool:
    """Aggregators word venues their own way, so for them the town is enough (title must still match)."""
    if (set(a.sources) <= aggregators) != (set(b.sources) <= aggregators):
        return norm_text(a.town) == norm_text(b.town)
    return _same_place(a, b)


AGGREGATOR_TITLE_THRESHOLD = 90


def _aggregator_title(a: Event, b: Event) -> bool:
    """With only the town to go on, a shared phrase isn't enough: one title must contain the
    other's words (news copies add words), or the two must read nearly alike."""
    ka, kb = _title_key(a.title).split(), _title_key(b.title).split()
    short, long_ = sorted((set(ka), set(kb)), key=len)
    if len(short) >= 2 and short <= long_:
        return True
    return fuzz.token_set_ratio(" ".join(ka), " ".join(kb)) >= AGGREGATOR_TITLE_THRESHOLD


def _is_dup(a: Event, b: Event, roundups: set[str] = frozenset(), aggregators: set[str] = frozenset()) -> bool:
    if not (a.kind == b.kind and _times_close(a, b) and _place_match(a, b, aggregators)):
        return False
    if (set(a.sources) <= aggregators) != (set(b.sources) <= aggregators):
        return _aggregator_title(a, b)
    return _same_title(a, b) or _roundup_pair(a, b, roundups)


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
    # an end must come after the (possibly borrowed) start
    primary.end = next((end for end in [primary.end] + [e.end for e in group]
                        if end and end > primary.start), None)
    primary.sources = sorted({s for e in group for s in e.sources})
    return primary


def _covered_by_span(e: Event, spans: list[Event]) -> Event | None:
    d = e.start.date()
    for s in spans:
        if s.start.date() <= d <= (s.end or s.start).date() and _same_place(e, s) \
                and fuzz.token_set_ratio(_title_key(e.title), _title_key(s.title)) >= TITLE_THRESHOLD:
            return s
    return None


def merge(events: list[Event], venue_sources: set[str], roundups: set[str] = frozenset(),
          aggregators: set[str] = frozenset()) -> list[Event]:
    spans = [e for e in events if e.kind in ("multi_day", "ongoing")]
    kept = []
    for e in events:
        span = _covered_by_span(e, spans) if e.kind == "single" else None
        if span:
            span.sources = sorted(set(span.sources) | set(e.sources))
        else:
            kept.append(e)
    events = kept
    by_day: dict[str, list[Event]] = defaultdict(list)
    for e in events:
        by_day[e.start.date().isoformat()].append(e)
    out: list[Event] = []
    for day_events in by_day.values():
        groups: list[list[Event]] = []
        for e in day_events:
            for g in groups:
                if any(_is_dup(e, x, roundups, aggregators) for x in g):
                    g.append(e)
                    break
            else:
                groups.append([e])
        out.extend(_combine(g, venue_sources) for g in groups)
    out.sort(key=lambda e: e.start)
    return out
