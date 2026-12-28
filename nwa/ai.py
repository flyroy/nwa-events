"""Thin wrapper around a small Claude model: event extraction and classification."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date

from .model import CATEGORIES

log = logging.getLogger(__name__)
MODEL = "claude-haiku-5-5"
_client = None

EXTRACT_SYSTEM = (
    "You read the text of an events web page and list the events on it as JSON. "
    "Return ONLY a JSON array. Each item: title, start (ISO local date or datetime, "
    "America/Chicago, e.g. 2027-01-14T19:30 or 2027-01-14), end (same format or null; for a multi-day event written as a range such as Feb. 12-13, the last day), "
    "all_day (bool), venue, town, url (absolute if the page shows one, else null), "
    "description (one short sentence). title is the event's own name: when the page heads a listing "
    "with a promotional headline, use the event name written in its text instead. Only include events whose date is written on the page. "
    "Never guess a date or year: if the year is missing, use the next occurrence on or after "
    "the given today date. Skip events before today."
)

CLASSIFY_SYSTEM = (
    "You sort local events for an adult in northwest Arkansas. For each item return "
    "{exclude, reason, category}. exclude=true for: church or religious-congregation events "
    "of any kind; events aimed at young children (story times, toddler or kids classes, kids "
    "camps); trivia nights; nightclub and bar nights (club parties, DJ nights, karaoke, bar bingo). "
    "Family festivals and parades that adults enjoy are NOT excluded. "
    "'Clubs & Meetups' means hobby and interest groups meeting (photography club, woodworkers guild, "
    "astronomy society, book club, quilters), never nightclubs or parties. "
    "category is exactly one of: " + "; ".join(CATEGORIES) + ". Each item has an index i. "
    "Return ONLY a JSON array with one result per item: {i, exclude, reason, category}."
)


def _get_client():
    global _client
    if _client is None:
        import anthropic

        key = os.environ.get("ANTHROPIC_API_KEY")
        # Without a key, the SDK uses Workload Identity Federation (ANTHROPIC_FEDERATION_RULE_ID etc.).
        _client = anthropic.Anthropic(api_key=key, max_retries=1) if key else anthropic.Anthropic(max_retries=1)
    return _client


def _complete(system: str, user: str) -> str:
    msg = _get_client().messages.create(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _parse_array(text: str) -> list | None:
    start = text.find("[")
    if start < 0:
        return None
    body = text[start:]
    end = body.rfind("]")
    if end >= 0:
        try:
            data = json.loads(body[: end + 1])
            return data if isinstance(data, list) else None
        except json.JSONDecodeError:
            pass
    # Answer was cut off: keep every complete object before the cut.
    items, dec, i = [], json.JSONDecoder(), 1
    while i < len(body):
        while i < len(body) and body[i] in " \n\r\t,":
            i += 1
        if i >= len(body) or body[i] != "{":
            break
        try:
            obj, i = dec.raw_decode(body, i)
        except json.JSONDecodeError:
            break
        items.append(obj)
    return items or None


def extract_events(page_text: str, source_name: str, today: date) -> list[dict]:
    user = f"Today is {today.isoformat()}. Source: {source_name}.\n\nPAGE TEXT:\n{page_text}"
    reply = _complete(EXTRACT_SYSTEM, user)
    data = _parse_array(reply)
    if data is None:
        log.warning("AI extraction for %s returned no JSON array: %.200r", source_name, reply)
        return []
    return [d for d in data if isinstance(d, dict) and d.get("title") and d.get("start")]


def map_category(label) -> str | None:
    if not isinstance(label, str):
        return None
    l = label.strip().lower()
    for c in CATEGORIES:
        if l == c.lower():
            return c
    for c in CATEGORIES:
        words = re.split(r"[ &]+", c.lower())
        if l in words or any(w and w in l.split() for w in words):
            return c
    return None


BATCH = 40


def classify(items: list[dict]) -> list[dict]:
    if len(items) > BATCH:
        return [r for i in range(0, len(items), BATCH) for r in classify(items[i:i + BATCH])]
    blank = [{"exclude": False, "reason": "", "category": None} for _ in items]
    if not items:
        return blank
    user = json.dumps([{"i": n, **it} for n, it in enumerate(items)], ensure_ascii=False)
    try:
        data = _parse_array(_complete(CLASSIFY_SYSTEM, user))
    except Exception as exc:  # sorting falls back to the rules; the run carries on
        log.warning("AI classification failed: %s", exc)
        return blank
    if not data:
        log.warning("AI classification returned unusable output")
        return blank
    out = list(blank)
    for pos, d in enumerate(data):
        if not isinstance(d, dict):
            continue
        n = d.get("i", pos if "i" not in d and len(data) == len(items) else None)
        if not isinstance(n, int) or not 0 <= n < len(items):
            continue
        out[n] = {
            "exclude": bool(d.get("exclude", False)),
            "reason": str(d.get("reason", "")),
            "category": map_category(d.get("category")),
        }
    return out
