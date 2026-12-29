"""Justin's rules: exclusions, categories, area, and event kinds."""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import yaml

from . import ai
from .geo import canonical, lookup
from .model import CATEGORIES, Event, RawEvent, event_id, norm_text, parse_local

RULES_FILE = Path(__file__).resolve().parent.parent / "config" / "rules.yaml"
ONGOING_DAYS = 14


@lru_cache(maxsize=4)
def load_rules(path: str = str(RULES_FILE)) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _has(words: list[str], text: str) -> str | None:
    t = f" {text.lower()} "
    for w in words:
        if re.search(rf"(?<![a-z0-9]){re.escape(w.lower())}(?![a-z0-9])", t):
            return w
    return None


def _override(rules: dict, title: str, venue: str) -> dict | None:
    for o in rules.get("overrides") or []:
        if re.search(o["match"], title, re.I) and (not o.get("venue") or o["venue"].lower() in venue.lower()):
            return o
    return None


def _category(rules: dict, raw: RawEvent) -> str | None:
    venue = (raw.venue or "").lower()
    for name, cat in (rules.get("venue_category") or {}).items():
        if name.lower() in venue:
            return cat
    if raw.category_hint in CATEGORIES:
        return raw.category_hint
    if raw.category_hint:
        cat =(rules.get("hint_category") or {}).get(raw.category_hint.lower())
        if cat:
            return cat
    for text in (raw.title, raw.description):
        for cat, words in (rules.get("category_keywords") or {}).items():
            if _has(words, text or ""):
                return cat
    return None


def _resolve_town(raw: RawEvent, source_defaults: dict) -> tuple[str, tuple[str, int]] | None:
    if raw.town:
        hit = lookup(raw.town)
        if hit:
            return canonical(raw.town) or raw.town.split(",")[0].strip(), hit
        return None
    default = (source_defaults.get(raw.source) or {}).get("town")
    hit = lookup(default)
    return (default, hit) if hit else None


def apply_rules(raws: list[RawEvent], source_defaults: dict, classify=ai.classify, rules: dict | None = None):
    rules = rules or load_rules()
    kept: list[tuple[RawEvent, Event]] = []
    dropped: list[dict] = []
    unclear: list[tuple[RawEvent, Event]] = []

    def drop(raw, reason):
        dropped.append({"title": raw.title, "source": raw.source, "reason": reason})

    for raw in raws:
        try:
            start, all_day = parse_local(raw.start)
            end = parse_local(raw.end)[0] if raw.end else None
        except Exception:  # one bad record never stops the run
            drop(raw, "bad date")
            continue
        if end and end < start:  # e.g. "10am-12" read as midnight; keep the start, lose the bad end
            end = None
        place = _resolve_town(raw, source_defaults)
        if not place:
            drop(raw, "outside area")
            continue
        town, (ring, miles) = place
        title, venue = raw.title.strip(), raw.venue or ""
        ev = Event(
            id=event_id(title, start, raw.venue), title=title, start=start, end=end,
            all_day=all_day or raw.all_day, venue=raw.venue, town=town, ring=ring, miles=miles,
            category="", url=raw.url, sources=[raw.source],
        )
        o = _override(rules, title, venue)
        if o:
            if o.get("exclude"):
                drop(raw, "override")
                continue
            ev.category = o["category"]
            kept.append((raw, ev))
            continue
        ex = rules["exclude_keywords"]
        hit_church = _has(ex.get("church", []), f"{title} {venue}")
        hit_kids = _has(ex.get("kids", []), title)
        if _has(ex.get("trivia", []), title):
            drop(raw, "trivia")
            continue
        if any(v.lower() in venue.lower() for v in rules.get("exclude_venues") or []):
            drop(raw, "excluded venue")
            continue
        keep = _has(rules.get("keep_keywords") or [], f"{title} {raw.description}")
        if (hit_church or hit_kids) and not keep:
            drop(raw, f"church ({hit_church})" if hit_church else f"kids ({hit_kids})")
            continue
        cat = None if (hit_church or hit_kids) else _category(rules, raw)
        if not cat and not (hit_church or hit_kids):
            cat = (source_defaults.get(raw.source) or {}).get("category")
        if cat:
            ev.category = cat
            kept.append((raw, ev))
        else:
            unclear.append((raw, ev))

    if unclear:
        items = [{"title": r.title, "venue": r.venue, "town": e.town, "description": (r.description or "")[:300]}
                 for r, e in unclear]
        results = list(classify(items) or [])
        if len(results) != len(unclear):
            results = [{"exclude": False, "reason": "", "category": None} for _ in unclear]
        for (raw, ev), res in zip(unclear, results):
            if res.get("exclude"):
                drop(raw, f"ai: {res.get('reason', '')}".strip())
                continue
            ev.category = res.get("category") or _category(rules, raw) or rules.get("default_category", CATEGORIES[3])
            kept.append((raw, ev))

    events = [ev for _, ev in kept]
    for ev in events:
        ev.kind = detect_kind([ev])
    return _collapse_weekly(_collapse_daily(events)), dropped


def detect_kind(group: list[Event]) -> str:
    if len(group) >= 3 and _is_weekly_run(sorted(e.start for e in group)):
        return "weekly"
    ev = group[0]
    if ev.end:
        days = (ev.end.date() - ev.start.date()).days
        if days > ONGOING_DAYS:
            return "ongoing"
        if days >= 1 and not (days == 1 and not ev.all_day and ev.end.hour < 6):
            return "multi_day"
    return "single"


def _is_weekly_run(starts) -> bool:
    return all((b.date() - a.date()).days == 7 for a, b in zip(starts, starts[1:]))


def _weekly_id(title: str, venue: str | None, weekday: int) -> str:
    key = f"weekly|{norm_text(title)}|{norm_text(venue)}|{weekday}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


DAILY_RUN_MIN = 5


def _collapse_daily(events: list[Event]) -> list[Event]:
    """Same event on 5+ days in a row (tours, light displays) becomes one ongoing entry."""
    groups: dict[tuple, list[Event]] = defaultdict(list)
    for e in events:
        if e.kind == "single":
            groups[(norm_text(e.title), norm_text(e.venue))].append(e)
    out = [e for e in events if e.kind != "single"]
    for group in groups.values():
        group.sort(key=lambda e: e.start)
        days = sorted({e.start.date() for e in group})
        runs, cur = [], [days[0]]
        for d in days[1:]:
            if (d - cur[-1]).days == 1:
                cur.append(d)
            else:
                runs.append(cur)
                cur = [d]
        runs.append(cur)
        long_days = {d for r in runs if len(r) >= DAILY_RUN_MIN for d in r}
        for r in runs:
            if len(r) >= DAILY_RUN_MIN:
                first = next(e for e in group if e.start.date() == r[0])
                last = [e for e in group if e.start.date() == r[-1]][-1]
                first.kind = "ongoing"
                first.end = last.start
                first.all_day = True
                first.sources = sorted({s for e in group if e.start.date() in r for s in e.sources})
                out.append(first)
        out.extend(e for e in group if e.start.date() not in long_days)
    out.sort(key=lambda e: e.start)
    return out


def _collapse_weekly(events: list[Event]) -> list[Event]:
    groups: dict[tuple, list[Event]] = defaultdict(list)
    for e in events:
        if e.kind == "single":
            groups[(norm_text(e.title), norm_text(e.venue), e.start.weekday())].append(e)
    out = [e for e in events if e.kind != "single"]
    for _, group in groups.items():
        group.sort(key=lambda e: e.start)
        # split into runs of consecutive weeks
        runs, cur = [], [group[0]]
        for e in group[1:]:
            if (e.start.date() - cur[-1].start.date()).days == 7:
                cur.append(e)
            elif (e.start.date() - cur[-1].start.date()).days == 0:
                out.append(e)  # same-day repeat: left for duplicate merge
            else:
                runs.append(cur)
                cur = [e]
        runs.append(cur)
        for run in runs:
            if detect_kind(run) == "weekly":
                first = run[0]
                first.kind = "weekly"
                first.weekday = first.start.weekday()
                first.dates = [e.start.date().isoformat() for e in run]
                first.end = run[-1].start
                first.id = _weekly_id(first.title, first.venue, first.weekday)
                first.sources = sorted({s for e in run for s in e.sources})
                out.append(first)
            else:
                out.extend(run)
    out.sort(key=lambda e: e.start)
    return out
