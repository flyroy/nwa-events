from nwa.model import RawEvent
from nwa.rules import apply_rules

DEFAULTS = {"src": {"town": "Rogers"}}


def raw(title, start="2027-01-14T19:30", venue=None, town="Rogers", desc="", hint=None, end=None, source="src"):
    return RawEvent(title=title, start=start, end=end, all_day=len(start) == 10, venue=venue, town=town,
                    url="https://x", description=desc, source=source, category_hint=hint)


class FakeClassify:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {"exclude": False, "reason": "", "category": "Talks & Classes"}

    def __call__(self, items):
        self.calls.extend(items)
        return [dict(self.result) for _ in items]


def run(raws, classify=None):
    return apply_rules(raws, DEFAULTS, classify=classify or FakeClassify())


def test_excludes_church():
    kept, dropped = run([raw("Christmas Cantata", venue="First Baptist Church")])
    assert kept == [] and "church" in dropped[0]["reason"]


def test_excludes_kids():
    kept, dropped = run([raw("Toddler Story Time"), raw("Kids Summer Art Camp")])
    assert kept == [] and len(dropped) == 2


def test_excludes_trivia():
    kept, _ = run([raw("Tuesday Trivia Night", venue="Bike Rack Brewing")])
    assert kept == []


def test_keeps_family_festival():
    kept, _ = run([raw("Rogers Family Fall Festival")])
    assert kept[0].category == "Festivals & Markets"


def test_keeps_adult_class():
    kept, _ = run([raw("Adult Wheel-Throwing Pottery Class")])
    assert kept[0].category == "Talks & Classes"


def test_symphony_keyword():
    kept, _ = run([raw("SoNA Masterworks III", venue="Walton Arts Center", town="Fayetteville")])
    assert kept[0].category == "Music & Symphony"
    assert kept[0].ring == "nwa" and kept[0].miles == 20


def test_venue_category():
    kept, _ = run([raw("An Evening With Someone", venue="Walmart AMP")])
    assert kept[0].category == "Music & Symphony"


def test_category_hint_used():
    kept, _ = run([raw("Razorbacks vs Tigers", hint="Sports", town="Fayetteville")])
    assert kept[0].category == "Sports"


def test_override_wins():
    kept, _ = run([raw("Amazeum After Dark: Science of Cocktails", venue="Scott Family Amazeum", town="Bentonville")])
    assert len(kept) == 1 and kept[0].category == "Food & Drink"


def test_outside_area_dropped():
    kept, dropped = run([raw("Concert", town="Little Rock")])
    assert kept == [] and dropped[0]["reason"] == "outside area"


def test_missing_town_uses_source_default():
    kept, _ = run([raw("Concert at the park", town=None)])
    assert kept[0].town == "Rogers"


def test_far_ring():
    kept, _ = run([raw("Big Tour", town="Tulsa", hint="Music")])
    assert kept[0].ring == "far"


def test_kind_ongoing():
    kept, _ = run([raw("American Landscapes Exhibition", start="2027-01-10", end="2027-04-30", venue="Crystal Bridges", town="Bentonville")])
    assert kept[0].kind == "ongoing"


def test_kind_multi_day():
    kept, _ = run([raw("Bikes Blues & BBQ Festival", start="2027-09-22", end="2027-09-25", town="Fayetteville")])
    assert kept[0].kind == "multi_day"


def test_kind_weekly_collapse():
    raws = [raw("Downtown Farmers Market", start=f"2027-01-{d:02d}T08:00", venue="Railyard Park") for d in (2, 9, 16, 23)]
    kept, _ = run(raws)
    assert len(kept) == 1
    ev = kept[0]
    assert ev.kind == "weekly" and ev.weekday == 5
    assert ev.dates == ["2027-01-02", "2027-01-09", "2027-01-16", "2027-01-23"]


def test_weekly_id_stable_as_weeks_pass():
    a, _ = run([raw("Open Mic", start=f"2027-01-{d:02d}T19:00", venue="Stage") for d in (4, 11, 18)])
    b, _ = run([raw("Open Mic", start=f"2027-01-{d:02d}T19:00", venue="Stage") for d in (11, 18, 25)])
    assert a[0].id == b[0].id


def test_two_dates_not_weekly():
    kept, _ = run([raw("Play", start=f"2027-01-{d:02d}T19:00", venue="Theater") for d in (2, 9)])
    assert len(kept) == 2 and all(e.kind == "single" for e in kept)


def test_classify_only_unclear():
    fake = FakeClassify()
    run([raw("SoNA Masterworks III", venue="Walton Arts Center", town="Fayetteville"), raw("Open Studio Night")], classify=fake)
    assert [c["title"] for c in fake.calls] == ["Open Studio Night"]


def test_classify_can_exclude():
    fake = FakeClassify({"exclude": True, "reason": "kids event", "category": None})
    kept, dropped = run([raw("Dino Discovery Morning")], classify=fake)
    assert kept == [] and "kids" in dropped[0]["reason"]


def test_kids_keyword_with_keep_keyword_goes_to_classifier():
    fake = FakeClassify({"exclude": False, "reason": "", "category": "Food & Drink"})
    kept, _ = run([raw("Adults Only Kids Menu Night")], classify=fake)
    assert len(kept) == 1 and len(fake.calls) == 1


def test_category_hint_exact_label():
    kept, _ = run([raw("Something Unusual", hint="Art & Museums")])
    assert kept[0].category == "Art & Museums"


def test_classifier_short_result_keeps_events():
    kept, _ = run([raw("Open Studio Night"), raw("Gallery Stroll Evening")], classify=lambda items: [])
    assert len(kept) == 2 and all(e.category for e in kept)


def test_daily_museum_tours_excluded():
    kept, _ = run([raw("Drop-in Tour: Collection Highlights", venue="Crystal Bridges", town="Bentonville")])
    assert kept == []


def test_library_routine_services_excluded():
    titles = ["ESL for Beginner, Intermediate & Advanced Levels", "Citizenship Class", "Clases de GED",
              "Volunteer Genealogy Assistance with DAR Members", "Bookmobile Stop – Grandview Apartments"]
    kept, _ = run([raw(t, venue="Fayetteville Public Library", town="Fayetteville") for t in titles])
    assert kept == []


def test_source_category_used_when_no_other_rule():
    kept, _ = apply_rules([raw("Arkansas vs. Tennessee", source="rz", town="Fayetteville")],
                          {"rz": {"town": "Fayetteville", "category": "Sports"}}, classify=FakeClassify())
    assert kept[0].category == "Sports"


def test_razorback_away_games_without_location_excluded():
    kept, _ = run([raw("Arkansas at NCAA Regionals", town="Fayetteville"), raw("Arkansas vs. Missouri", venue="Bud Walton Arena", town="Fayetteville")])
    assert [e.title for e in kept] == ["Arkansas vs. Missouri"]


def test_library_non_outings_excluded():
    titles = ["American Red Cross Blood Drive", "ServSafe® Food Protection Manager Certification", "CFI Orientation: Audio Studio"]
    kept, _ = run([raw(t, venue="Fayetteville Public Library", town="Fayetteville") for t in titles])
    assert kept == []


def test_missing_start_does_not_crash():
    bad = RawEvent(title="Broken", start=None, source="src")
    kept, dropped = run([bad, raw("Fine Concert")])
    assert [e.title for e in kept] == ["Fine Concert"] and dropped[0]["reason"] == "bad date"


def test_daily_repeats_become_one_ongoing_entry():
    raws = [raw("AudaTours Audio Tour", start=f"2027-01-{d:02d}T12:00", venue="Downtown", town="Bentonville") for d in range(4, 12)]
    kept, _ = run(raws)
    assert len(kept) == 1 and kept[0].kind == "ongoing"
    assert kept[0].start.date().isoformat() == "2027-01-04" and kept[0].end.date().isoformat() == "2027-01-11"


def test_club_meetings_get_clubs_category():
    kept, _ = run([raw("Photographic Society Monthly Meeting", venue="Library"), raw("Woodcarvers Guild Sunday Carve-In")])
    assert [e.category for e in kept] == ["Clubs & Meetups", "Clubs & Meetups"]


def test_nightclub_venues_excluded():
    kept, dropped = run([raw("Punks Feed People", venue="George's Majestic Lounge", town="Fayetteville"),
                         raw("Late Show", venue="JJ's Live", town="Fayetteville")])
    assert kept == [] and all("venue" in d["reason"] for d in dropped)


def test_bar_nights_excluded():
    kept, _ = run([raw("Karaoke at the Gravel Bar at Wanderoo", town="Eureka Springs"), raw("Sourdough Basics Class")])
    assert [e.title for e in kept] == ["Sourdough Basics Class"]


def test_jazz_club_concert_is_not_a_club_meeting():
    kept, _ = run([raw("Starrlight Jazz Club: Huntertones", venue="Walton Arts Center", town="Fayetteville")])
    assert kept[0].category == "Music & Symphony"


def test_end_before_start_is_dropped():
    kept, _ = run([raw("Noon Year's Eve Party", start="2026-12-31T10:00", end="2026-12-31T00:00")])
    assert len(kept) == 1 and kept[0].end is None


def test_end_after_start_is_kept():
    kept, _ = run([raw("Gallery Talk", start="2027-01-14T10:00", end="2027-01-14T12:00")])
    assert kept[0].end is not None and kept[0].end.hour == 12


def test_guided_house_tours_excluded():
    kept, _ = run([raw("Frank Lloyd Wright Tours - Guided", venue="Frank Lloyd Wright House", town="Bentonville")])
    assert kept == []


def test_musicians_of_bremen_is_theater():
    from nwa.rules import apply_rules
    kept, _ = apply_rules([raw("The Musicians of Bremen, LIVE! (morning show)", venue="Tulsa PAC", town="Tulsa")],
                          {"src": {"town": "Tulsa"}}, classify=FakeClassify())
    assert kept[0].category == "Theater & Comedy"


def test_chamber_ribbon_cuttings_excluded():
    kept, _ = run([raw("Don Peters Construction's Ribbon Cutting"), raw("Sips on the Bricks", venue="Downtown Rogers")])
    assert [e.title for e in kept] == ["Sips on the Bricks"]


def test_misspelled_town_shown_by_its_proper_name():
    kept, _ = run([raw("Rug Tufting Workshop", venue="Crystal Bridges", town="Benonville")])
    assert kept[0].town == "Bentonville"


def test_chamber_member_events_excluded():
    # Justin, 30 Dec 2026: no chamber member-oriented events
    titles = ["Annual Celebration of Business & Community", "NWA Spring Job Fair", "Sporting Clays Classic",
              "Chamber Golf Tournament", "Sips on the Bricks"]
    kept, _ = run([raw(t) for t in titles])
    assert [e.title for e in kept] == ["Sips on the Bricks"]
