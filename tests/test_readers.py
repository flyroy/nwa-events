import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from nwa.readers import READERS, ReaderError

FIX = Path(__file__).parent / "fixtures"


def fake_fetch(path):
    return lambda url: (FIX / path).read_text()


def test_ical_expands_recurrence():
    src = {"name": "test", "url": "https://x/cal.ics", "method": "ical", "town": "Rogers"}
    out = READERS["ical"](src, fake_fetch("sample.ics"), today=date(2027, 1, 1))
    markets = [e for e in out if e.title == "Downtown Farmers Market"]
    assert len(markets) == 6
    assert markets[0].start.startswith("2027-01-02T08:00")
    assert all(e.source == "test" for e in out)
    assert not any(e.title == "Past Thing" for e in out)
    talk = [e for e in out if e.title == "Curator Talk"][0]
    assert talk.venue == "Crystal Bridges" and talk.description == "An afternoon talk."


def test_jsonld_events():
    src = {"name": "venue", "url": "https://x/events", "method": "jsonld", "town": "Fayetteville"}
    out = READERS["jsonld"](src, fake_fetch("jsonld_page.html"), today=date(2027, 1, 1))
    assert len(out) == 2
    jazz = [e for e in out if e.title == "Winter Jazz Night"][0]
    assert jazz.venue == "The Momentary" and jazz.town == "Bentonville"
    assert jazz.url == "https://example.org/jazz"
    pops = [e for e in out if e.title == "Symphony Pops"][0]
    assert pops.start == "2027-02-06" and pops.all_day
    assert pops.town == "Fayetteville"
    assert pops.url == "https://x/events"


def test_ticketmaster_pages(monkeypatch):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "k123")
    seen = []

    def fetch(url):
        seen.append(url)
        page = int(parse_qs(urlparse(url).query)["page"][0])
        return (FIX / f"tm_page{page + 1}.json").read_text()

    src = {"name": "tm-rogers", "method": "ticketmaster", "params": {"latlong": "36.33,-94.12", "radius": 40}}
    out = READERS["ticketmaster"](src, fetch, today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Rock Band", "Comedy Show", "Razorbacks Baseball"]
    assert out[0].category_hint == "Music" and out[0].town == "Rogers" and out[0].venue == "Walmart AMP"
    assert out[0].start == "2027-05-01T19:30:00"
    assert out[2].all_day and out[2].start == "2027-04-10"
    q = parse_qs(urlparse(seen[0]).query)
    assert q["apikey"] == ["k123"] and q["latlong"] == ["36.33,-94.12"] and q["radius"] == ["40"]
    assert q["unit"] == ["miles"] and q["size"] == ["200"]
    assert q["startDateTime"][0].startswith("2027-01-01T") and q["endDateTime"][0].startswith("2027-06-30T")
    assert len(seen) == 2


def test_ticketmaster_missing_key_raises(monkeypatch):
    monkeypatch.delenv("TICKETMASTER_API_KEY", raising=False)
    with pytest.raises(ReaderError):
        READERS["ticketmaster"]({"name": "tm", "method": "ticketmaster", "params": {}}, lambda u: "{}", today=date(2027, 1, 1))
