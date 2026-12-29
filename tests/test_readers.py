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


def test_ace_reader():
    src = {"name": "wac", "url": "https://waltonartscenter.org/ace-api/events", "method": "ace", "town": "Fayetteville"}
    seen = []
    out = READERS["ace"](src, lambda u: (seen.append(u), (FIX / "ace.json").read_text())[1], today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Dover Quartet"]
    e = out[0]
    assert e.start == "2027-01-07T19:00:00" and e.venue == "Walton Arts Center"
    assert e.url == "https://waltonartscenter.org/link/abc.aspx?epslanguage=en&performanceId=33316"
    assert e.town == "Fayetteville"
    assert "startDate=2027-01-01" in seen[0] and "endDate=2027-06-30" in seen[0]


def test_communico_reader_keeps_adult_only():
    src = {"name": "faylib", "method": "communico", "params": {"base": "https://faylib.libnet.info"}, "town": "Fayetteville"}
    seen = []
    out = READERS["communico"](src, lambda u: (seen.append(u), (FIX / "communico.json").read_text())[1], today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Books & Brews (Flyway Brewing Co.)"]
    e = out[0]
    assert e.start == "2027-01-06T18:00:00" and e.end == "2027-01-06T19:00:00"
    assert e.venue == "Flyway Brewing Company" and e.category_hint == "Talks & Classes"
    assert "eeventcaldata" in seen[0] and "2027-01-01" in seen[0]


def test_jsonld_unknown_town_kept_as_text():
    html = """<script type="application/ld+json">{"@type":"SportsEvent","name":"Arkansas at Vanderbilt","startDate":"2027-01-05T20:00",
    "location":{"@type":"Place","name":"Nashville, Tenn.","address":"Nashville, Tenn."}}</script>"""
    src = {"name": "rz", "url": "https://x", "method": "jsonld", "town": "Fayetteville"}
    out = READERS["jsonld"](src, lambda u: html, today=date(2027, 1, 1))
    assert out[0].town == "Nashville, Tenn."


def test_jsonld_place_name_with_town():
    html = """<script type="application/ld+json">{"@type":"SportsEvent","name":"Arkansas vs. ULM","startDate":"2027-01-05T18:30",
    "location":{"@type":"Place","name":"Fayetteville, Ark."}}</script>"""
    out = READERS["jsonld"]({"name": "rz", "url": "https://x", "method": "jsonld", "town": "Fayetteville"}, lambda u: html, today=date(2027, 1, 1))
    assert out[0].town == "Fayetteville"


def test_communico_strips_registration_star():
    import json as _j
    data = [{"id": "9", "title": "CFI Orientation: Audio Studio * ", "raw_start_time": "2027-01-22 09:30:00", "agesArray": ["Adult"], "location": "FPL"}]
    out = READERS["communico"]({"name": "l", "method": "communico", "params": {"base": "https://b"}, "town": "Fayetteville"},
                               lambda u: _j.dumps(data), today=date(2027, 1, 1))
    assert out[0].title == "CFI Orientation: Audio Studio"



def test_jsonld_keeps_running_event_and_item_lists():
    html = """<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"ItemList","itemListElement":[
    {"@type":"ListItem","position":1,"item":{"@type":"Event","name":"Christmas Dinner Show","startDate":"2026-11-10","endDate":"2027-01-02"}}]}]}</script>"""
    out = READERS["jsonld"]({"name": "b", "url": "https://x", "method": "jsonld", "town": "Branson"}, lambda u: html, today=date(2026, 12, 26))
    assert [e.title for e in out] == ["Christmas Dinner Show"]


def test_ical_all_day_end_is_exclusive():
    ics_text = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:f
SUMMARY:Art Fair
DTSTART;VALUE=DATE:20270320
DTEND;VALUE=DATE:20270321
END:VEVENT
BEGIN:VEVENT
UID:g
SUMMARY:Craft Weekend
DTSTART;VALUE=DATE:20270320
DTEND;VALUE=DATE:20270322
END:VEVENT
END:VCALENDAR
"""
    out = READERS["ical"]({"name": "c", "url": "u", "method": "ical", "town": "Rogers"}, lambda u: ics_text, today=date(2027, 1, 1))
    fair = [e for e in out if e.title == "Art Fair"][0]
    weekend = [e for e in out if e.title == "Craft Weekend"][0]
    assert fair.end is None or fair.end == "2027-03-20"
    assert weekend.end == "2027-03-21"


def test_tribe_reader_pages_and_cleans_titles():
    seen = []

    def fetch(url):
        seen.append(url)
        return (FIX / ("tribe_page2.json" if "page=2" in url else "tribe_page1.json")).read_text()

    src = {"name": "shiloh", "url": "https://shilohmuseum.org", "method": "tribe", "town": "Springdale"}
    out = READERS["tribe"](src, fetch, today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Handweavers Guild – Monthly Meeting", "Quilt Show"]
    g = out[0]
    assert g.start == "2027-01-09T10:00:00" and g.end == "2027-01-09T12:30:00" and g.venue == "Shiloh Meeting Hall" and g.town == "Springdale"
    assert out[1].all_day and out[1].start == "2027-02-01" and out[1].end == "2027-02-03"
    assert "/wp-json/tribe/events/v1/events" in seen[0] and "start_date=2027-01-01" in seen[0]


def test_shopify_class_reader_keeps_bookable_dated_classes():
    src = {"name": "honeycomb", "url": "https://shop.example/collections/public-cooking-classes", "method": "shopify",
           "town": "Rogers", "venue_name": "Honeycomb Kitchen Shop"}
    out = READERS["shopify"](src, lambda u: (FIX / "shopify_classes.json").read_text(), today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Hearty Winter Dishes: Fresh from the Frost"]
    e = out[0]
    assert e.start == "2027-01-06T18:30:00" and e.venue == "Honeycomb Kitchen Shop"
    assert e.url == "https://shop.example/products/hearty-winter" and e.category_hint == "Talks & Classes"


def test_jsonld_skips_online_only_events():
    html = """<script type="application/ld+json">[{"@type":"Event","name":"Zoom Talk","startDate":"2027-01-05T18:00-06:00",
    "eventAttendanceMode":"https://schema.org/OnlineEventAttendanceMode","location":{"@type":"VirtualLocation","url":"https://zoom"}},
    {"@type":"Event","name":"Photo Walk","startDate":"2027-01-06T09:00-06:00","location":{"@type":"Place","name":"Crystal Bridges","address":{"addressLocality":"Bentonville"}}}]</script>"""
    out = READERS["jsonld"]({"name": "m", "url": "https://x", "method": "jsonld", "town": "Fayetteville"}, lambda u: html, today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Photo Walk"]


def test_imperisoft_workshop_reader():
    src = {"name": "essa", "url": "https://reg.example/essa-art/Search/Registration.aspx", "method": "imperisoft", "town": "Eureka Springs"}
    out = READERS["imperisoft"](src, lambda u: (FIX / "imperisoft.html").read_text(), today=date(2027, 1, 1))
    assert [e.title for e in out] == ["Intro to Drawing at the ESCC", "Scandinavian Bentwood Boxes"]
    a, b = out
    assert a.start == "2027-02-06T09:30:00" and a.end is None and a.venue == "Eureka Springs Community Center"
    assert b.start == "2027-03-18T09:00:00" and b.end == "2027-03-21T16:00:00" and b.venue == "Wood Studio"
    assert a.category_hint == "Talks & Classes" and a.url == src["url"]


def test_http_fetch_retries_once_after_a_timeout(monkeypatch):
    import requests
    from nwa import readers

    calls = []

    class Resp:
        text = "ok"

        def raise_for_status(self):
            pass

    def fake_get(url, **kw):
        calls.append(url)
        if len(calls) == 1:
            raise requests.exceptions.ReadTimeout("slow")
        return Resp()

    monkeypatch.setattr(readers.requests, "get", fake_get)
    monkeypatch.setattr(readers.time, "sleep", lambda s: None)
    assert readers.http_fetch("https://example.org") == "ok" and len(calls) == 2


def test_http_fetch_gives_up_after_second_timeout(monkeypatch):
    import pytest
    import requests
    from nwa import readers

    def fake_get(url, **kw):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(readers.requests, "get", fake_get)
    monkeypatch.setattr(readers.time, "sleep", lambda s: None)
    with pytest.raises(requests.exceptions.ConnectionError):
        readers.http_fetch("https://example.org")


def test_ical_civicplus_meeting_is_cleaned_up():
    ics_text = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "BEGIN:VEVENT", "UID:1", "SUMMARY:Planning Commission Meeting",
        "DTSTART:20270105T173000", "DTEND:20270105T235900",
        "LOCATION:<p>Rogers City Hall</p> - 301 W Chestnut  Rogers AR 72756",
        "DESCRIPTION: https://www.rogersar.gov/calendar.aspx?EID=1",
        "URL:/common/modules/iCalendar/iCalendar.aspx?feed=calendar&catID=14", "END:VEVENT",
        "BEGIN:VEVENT", "UID:2", "SUMMARY:Board of Adjustment",
        "DTSTART:20270113T160000", "DTEND:20270113T170000",
        "LOCATION: -     ", "URL:/common/x", "END:VEVENT",
        "BEGIN:VEVENT", "UID:3", "SUMMARY:Public Arts Commission", "DTSTART:20270311T163000",
        "LOCATION:Due to the COVID-19 pandemic\\, meetings are being held virtually via Zoom.  Please contact City Hall -   Rogers AR 72756",
        "END:VEVENT", "END:VCALENDAR", ""])
    src = {"name": "c", "url": "https://city.example/feed", "page": "https://city.example/calendar",
           "method": "ical", "town": "Rogers", "category": "City Meetings"}
    a, b, c = sorted(READERS["ical"](src, lambda u: ics_text, today=date(2027, 1, 1)), key=lambda e: e.start)
    assert (a.venue, a.end, a.url) == ("Rogers City Hall", None, "https://www.rogersar.gov/calendar.aspx?EID=1")
    assert a.category_hint == "City Meetings"
    assert (b.venue, b.url) == (None, "https://city.example/calendar") and b.end.startswith("2027-01-13T17:00")
    assert c.venue is None


def test_ai_reader_only_venue_skips_other_places(monkeypatch):
    from nwa.readers import ai_extract
    items = [{"title": "Boat Show", "start": "2027-01-14", "venue": "Rogers Convention Center"},
             {"title": "Sidebar Party", "start": "2027-01-14", "venue": None}]
    monkeypatch.setattr(ai_extract.ai, "extract_events", lambda *a: items)
    src = {"name": "r", "url": "u", "town": "Rogers", "only_venue": "convention"}
    out = ai_extract.read(src, lambda u: "<p>January 14, 2027</p>", date(2027, 1, 1))
    assert [e.title for e in out] == ["Boat Show"]


def test_accrisoft_calendar_reader():
    base = "https://www.rogerslowell.com/"
    pages = {base + "index.php?src=events&srctype=events_lister_community&pos=0,100,100": "list.html"}
    for slug in ["2026/06/06/community-event/keith-haring-in-3d", "2027/01/14/community-event/studio-55-watercolors",
                 "2027/05/19/community-event/chuwi", "2027/12/04/signature-events/sips-on-the-bricks"]:
        pages[f"{base}events/{slug}/"] = slug.rsplit("/", 1)[1] + ".html"
    fetched = []

    def fetch(url):
        fetched.append(url)
        return (FIX / "accrisoft" / pages[url]).read_text()

    src = {"name": "rlc", "url": next(iter(pages)), "method": "accrisoft", "town": "Rogers"}
    out = {e.title: e for e in READERS["accrisoft"](src, fetch, today=date(2027, 1, 1))}
    assert len(fetched) == 5  # list page once, each event page once
    assert set(out) == {"Keith Haring in 3D", "Studio 55+ | Watercolors", "Chuwi", "Sips on the Bricks"}
    c = out["Chuwi"]
    assert c.start == "2027-05-19T19:00:00" and c.end is None and not c.all_day
    assert c.venue == "The Momentary" and c.town == "Bentonville"
    assert c.url == "https://themomentary.org/calendar/chuwi/" and c.source == "rlc"
    w = out["Studio 55+ | Watercolors"]
    assert w.start == "2027-01-14T09:00:00" and w.end == "2027-03-04T11:30:00" and w.venue == "Crystal Bridges"
    k = out["Keith Haring in 3D"]  # running exhibition, started before today
    assert k.start == "2026-06-06T10:00:00" and k.end == "2027-01-25T18:00:00" and k.town == "Bentonville"
    s = out["Sips on the Bricks"]  # no address: venue from the location name, town from the source
    assert s.venue == "Downtown Rogers" and s.town == "Rogers" and s.start == "2027-12-04T16:00:00"
    assert s.url == "https://www.rogerslowell.com/events/2027/12/04/signature-events/sips-on-the-bricks/"
    assert all(e.town == e.town.strip() for e in out.values())


def test_accrisoft_skips_finished_events():
    base = "https://www.rogerslowell.com/"
    pages = {"L": "list.html"}
    for slug in ["2026/06/06/community-event/keith-haring-in-3d", "2027/01/14/community-event/studio-55-watercolors",
                 "2027/05/19/community-event/chuwi", "2027/12/04/signature-events/sips-on-the-bricks"]:
        pages[f"{base}events/{slug}/"] = slug.rsplit("/", 1)[1] + ".html"
    src = {"name": "rlc", "url": base + "index.php?x", "method": "accrisoft", "town": "Rogers"}
    fetch = lambda url: (FIX / "accrisoft" / pages.get(url, "list.html")).read_text()
    out = READERS["accrisoft"](src, fetch, today=date(2027, 2, 1))
    assert sorted(e.title for e in out) == ["Chuwi", "Sips on the Bricks", "Studio 55+ | Watercolors"]
