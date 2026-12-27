"""Compare with last week's run: New tags, carry-forward for broken sources, health."""
from __future__ import annotations

from datetime import date

from .model import Event, RawEvent

DROP_RATIO = 0.4
DROP_MIN = 5


def _future(e: dict, today: date) -> bool:
    last = (e.get("end") or e["start"])[:10]
    if e.get("kind") == "weekly" and e.get("dates"):
        last = e["dates"][-1]
    return last >= today.isoformat()


def _to_raws(e: dict, source: str, today: date) -> list[RawEvent]:
    def mk(start, end=None):
        return RawEvent(title=e["title"], start=start, end=end, all_day=e.get("all_day", False),
                        venue=e.get("venue"), town=e.get("town"), url=e.get("url"),
                        source=source, category_hint=e.get("category"))

    if e.get("kind") == "weekly" and e.get("dates"):
        time_part = e["start"][10:]
        return [mk(d + time_part) for d in e["dates"] if d >= today.isoformat()]
    return [mk(e["start"], e.get("end"))]


def on_venue(prev_events: list[dict], only_venue: dict[str, str]) -> list[dict]:
    """Forget what a venue-only source listed last time at other places, so it isn't restored."""
    out = []
    for e in prev_events:
        venue = (e.get("venue") or "").lower()
        sources = [n for n in e.get("sources", []) if n not in only_venue or only_venue[n].lower() in venue]
        if sources:
            out.append({**e, "sources": sources})
    return out


def carry_forward(results: dict, prev_health: dict, prev_events: list[dict], today: date,
                  may_be_empty=frozenset()):
    """may_be_empty: sources whose page is often empty between seasons. Zero events counts as ok
    for them, unless events they listed last time are still upcoming (then the reader broke)."""
    prev_sources = (prev_health or {}).get("sources", {})
    out: dict[str, list[RawEvent]] = {}
    health: dict = {"sources": {}}
    for name, result in results.items():
        prev = prev_sources.get(name, {})
        good = prev.get("good_count", 0)
        error = None
        if isinstance(result, Exception):
            count, error = 0, f"{type(result).__name__}: {result}"[:300]
        else:
            count = len(result)
            if count == 0:
                if not (name in may_be_empty and not any(
                        name in e.get("sources", []) and _future(e, today) for e in prev_events)):
                    error = "no events returned"
            elif good >= DROP_MIN and count < DROP_RATIO * good:
                error = f"only {count} events (usually {good})"
        if error is None:
            out[name] = list(result)
            health["sources"][name] = {"status": "ok", "count": count, "good_count": count,
                                       "last_ok": today.isoformat(), "error": None}
        else:
            restored = [r for e in prev_events if name in e.get("sources", []) and _future(e, today)
                        for r in _to_raws(e, name, today)]
            fresh = [] if isinstance(result, Exception) else list(result)
            out[name] = restored if len(restored) >= len(fresh) else fresh
            health["sources"][name] = {"status": "failed", "count": count, "good_count": good,
                                       "last_ok": prev.get("last_ok"), "error": error}
    return out, health


def stamp_first_seen(events: list[Event], prev_events: list[dict], today: date) -> None:
    seen = {e["id"]: e.get("first_seen") for e in prev_events}
    for ev in events:
        ev.first_seen = seen.get(ev.id) or today.isoformat()


def issue_body(health: dict) -> str | None:
    failed = {n: s for n, s in health.get("sources", {}).items() if s.get("status") == "failed"}
    if not failed:
        return None
    lines = ["These sources had problems in the latest weekly refresh. Their events from the last good run are still on the page.", ""]
    for n, s in sorted(failed.items()):
        lines.append(f"- **{n}**: {s.get('error')} (last good run: {s.get('last_ok') or 'never'})")
    return "\n".join(lines) + "\n"
