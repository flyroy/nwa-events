from datetime import datetime

from nwa.dedupe import merge
from nwa.model import CHI, Event


def ev(title, day, hour=None, venue="Walton Arts Center", source="x", url=None, town="Fayetteville"):
    start = datetime(2027, 1, day, hour or 0, 30 if hour else 0, tzinfo=CHI)
    return Event(id=f"{title}{day}{source}", title=title, start=start, end=None, all_day=hour is None, venue=venue,
                 town=town, ring="nwa", miles=20, category="Music & Symphony", url=url or f"https://{source}/e",
                 sources=[source])


def test_merges_title_variants():
    a = ev("Masterworks III", 14, 19, source="tm-rogers", url="https://ticketmaster.com/e")
    b = ev("SoNA Masterworks III: Brahms", 14, None, source="sona", url="https://sona.example/brahms")
    out = merge([a, b], venue_sources={"sona"})
    assert len(out) == 1
    m = out[0]
    assert (m.start.hour, m.start.minute, m.all_day) == (19, 30, False)
    assert m.url == "https://sona.example/brahms"
    assert sorted(m.sources) == ["sona", "tm-rogers"]


def test_different_days_not_merged():
    assert len(merge([ev("Masterworks III", 14, 19), ev("Masterworks III", 16, 19)], set())) == 2


def test_different_venues_not_merged():
    a = ev("Jazz Night", 14, 19, venue="George's Majestic Lounge")
    b = ev("Jazz Night", 14, 19, venue="The Momentary", town="Bentonville")
    assert len(merge([a, b], set())) == 2


def test_missing_venue_same_town_merges():
    a = ev("Winter Lights Festival", 14, None, venue=None, source="visit")
    b = ev("Winter Lights Festival", 14, None, venue="Downtown Square", source="downtown")
    assert len(merge([a, b], set())) == 1


def test_prefers_non_ticketmaster_url_without_venue_source():
    a = ev("Comedy Night", 14, 20, source="tm-rogers", url="https://ticketmaster.com/c")
    b = ev("Comedy Night", 14, 20, source="visit-rogers", url="https://visitrogers.example/c")
    assert merge([a, b], set())[0].url == "https://visitrogers.example/c"


def test_matinee_and_evening_not_merged():
    a = ev("The Nutcracker", 14, 14, source="wac")
    b = ev("The Nutcracker", 14, 19, source="visit")
    assert len(merge([a, b], set())) == 2


def test_nightly_listing_absorbed_by_multi_day_run():
    run_ev = Event(id="r", title="Bikes Blues & BBQ", start=datetime(2027, 1, 15, tzinfo=CHI), end=datetime(2027, 1, 17, tzinfo=CHI),
                   all_day=True, venue=None, town="Fayetteville", ring="nwa", miles=20, category="Festivals & Markets",
                   url="https://bbbq", sources=["bbbq"], kind="multi_day")
    night = ev("Bikes, Blues and BBQ", 16, 18, venue=None, source="visit")
    out = merge([run_ev, night], {"bbbq"})
    assert len(out) == 1 and sorted(out[0].sources) == ["bbbq", "visit"]


def test_borrowed_end_before_start_is_not_used():
    a = ev("Noon Year's Eve", 14, 10, venue="Crystal Bridges", source="cb")
    b = ev("Noon Year's Eve", 14, None, venue="Crystal Bridges", source="dt")
    b.end = datetime(2027, 1, 14, 0, 0, tzinfo=CHI)
    out = merge([a, b], venue_sources={"cb"})
    assert len(out) == 1 and out[0].end is None


def test_all_day_primary_drops_own_end_once_timed():
    a = ev("Winter Market", 14, None, venue="Crystal Bridges", source="cb")
    a.end = datetime(2027, 1, 14, 0, 0, tzinfo=CHI)
    b = ev("Winter Market", 14, 17, venue="Crystal Bridges", source="dt")
    out = merge([a, b], venue_sources={"cb"})
    assert out[0].start.hour == 17 and out[0].end is None


def test_different_city_meetings_at_the_same_time_stay_separate():
    a = ev("Planning Commission Meeting", 14, 17, venue="Rogers City Hall", source="rogers-meetings")
    b = ev("Historic District Commission Meeting", 14, 17, venue="Rogers City Hall", source="rogers-meetings")
    a.category = b.category = "City Meetings"
    assert len(merge([a, b], set())) == 2


def test_roundup_headline_merges_into_venue_listing_same_day():
    a = ev("NWA Boat and Outdoor Expo", 14, None, venue="Rogers Convention Center", source="boat")
    b = ev("Get a Head Start on Lake Season", 14, 15, venue="Rogers Convention Center", source="roundup")
    out = merge([b, a], venue_sources={"boat"}, roundups={"roundup"})
    assert len(out) == 1 and out[0].title == "NWA Boat and Outdoor Expo" and out[0].start.hour == 15


def test_roundup_keeps_events_at_other_venues():
    a = ev("NWA Boat and Outdoor Expo", 14, None, venue="Rogers Convention Center", source="boat")
    b = ev("Frost Fest", 14, 13, venue="Washington County Fairgrounds", source="roundup")
    assert len(merge([a, b], {"boat"}, roundups={"roundup"})) == 2


def test_aggregator_copy_merges_despite_different_venue_wording():
    a = ev("Winter Break Wonders", 14, 11, venue="Museum Wide", source="cb", town="Bentonville")
    b = ev("Winter Break Wonders", 14, 11, venue="Crystal Bridges", source="daily", town="Bentonville")
    out = merge([a, b], {"cb"}, aggregators={"daily"})
    assert len(out) == 1 and out[0].venue == "Museum Wide"


def test_aggregator_keeps_different_events_in_the_same_town():
    a = ev("Tiffany Exhibition", 14, 11, venue="Museum Wide", source="cb", town="Bentonville")
    b = ev("Winter Break Wonders", 14, 11, venue="Crystal Bridges", source="daily", town="Bentonville")
    assert len(merge([a, b], {"cb"}, aggregators={"daily"})) == 2


def test_chamber_copy_merges_with_venue_room_name():
    import yaml
    from pathlib import Path
    src = {s["name"]: s for s in yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "sources.yaml").read_text())["sources"]}
    aggregators = {n for n, s in src.items() if s.get("aggregator")}
    a = ev("Jonathan Richman", 20, 20, venue="RØDE House", source="momentary", town="Bentonville")
    b = ev("Live! On Stage: Jonathan Richman Featuring Tommy Larkins on the Drums!", 20, 20, venue="The Momentary",
           source="rogers-lowell-community", town="Bentonville")
    out = merge([a, b], {"momentary"}, aggregators=aggregators)
    assert len(out) == 1 and out[0].title == "Jonathan Richman"


def test_aggregator_copy_needs_more_than_shared_words():
    # "year's eve" alone made the chamber's Noon Year's Eve swallow the downtown party (29 Dec 2026)
    a = ev("Downtown Bentonville’s New Year’s Eve Party!", 31, None, venue="Ledger", source="vb", town="Bentonville")
    b = ev("Noon Year's Eve", 31, 10, venue="Crystal Bridges", source="daily", town="Bentonville")
    assert len(merge([a, b], {"vb"}, aggregators={"daily"})) == 2
    c = ev("Downtown Bentonville Inc.'s New Year's Eve: Ultimate House Party", 31, None, venue="Downtown", source="daily", town="Bentonville")
    assert len(merge([a, c], {"vb"}, aggregators={"daily"})) == 1
