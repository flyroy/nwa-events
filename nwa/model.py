"""Event shapes and date helpers. All times are America/Chicago."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from dateutil import parser as dtparser

CHI = ZoneInfo("America/Chicago")

CATEGORIES = [
    "Music & Symphony",
    "Theater & Comedy",
    "Art & Museums",
    "Festivals & Markets",
    "Food & Drink",
    "Sports",
    "Outdoors",
    "Talks & Classes",
    "Clubs & Meetups",
    "City Meetings",
]

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class RawEvent:
    title: str
    start: str
    end: str | None = None
    all_day: bool = False
    venue: str | None = None
    town: str | None = None
    url: str | None = None
    description: str = ""
    source: str = ""
    category_hint: str | None = None


@dataclass
class Event:
    id: str
    title: str
    start: datetime
    end: datetime | None
    all_day: bool
    venue: str | None
    town: str | None
    ring: str
    miles: int
    category: str
    url: str | None
    sources: list[str] = field(default_factory=list)
    first_seen: str = ""
    kind: str = "single"
    weekday: int | None = None
    dates: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "start": fmt_local(self.start, self.all_day),
            "end": fmt_local(self.end, self.all_day) if self.end else None,
            "all_day": self.all_day,
            "venue": self.venue,
            "town": self.town,
            "ring": self.ring,
            "miles": self.miles,
            "category": self.category,
            "url": self.url,
            "sources": self.sources,
            "first_seen": self.first_seen,
            "kind": self.kind,
            "weekday": self.weekday,
            "dates": self.dates,
        }


def fmt_local(dt: datetime, all_day: bool) -> str:
    dt = dt.astimezone(CHI)
    return dt.date().isoformat() if all_day else dt.strftime("%Y-%m-%dT%H:%M")


def parse_local(value: str) -> tuple[datetime, bool]:
    """Parse a date or datetime string into a Chicago-aware datetime.

    Date-only strings are local dates (all day). Strings with an offset or Z are
    converted to Chicago time. Naive datetimes are taken as Chicago local time.
    """
    value = value.strip()
    if _DATE_ONLY.match(value):
        d = date.fromisoformat(value)
        return datetime.combine(d, time(0, 0), tzinfo=CHI), True
    dt = dtparser.isoparse(value) if "T" in value else dtparser.parse(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CHI)
    return dt.astimezone(CHI), False


def norm_text(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def event_id(title: str, start: datetime, venue: str | None) -> str:
    key = f"{norm_text(title)}|{start.astimezone(CHI).date().isoformat()}|{norm_text(venue)}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]
