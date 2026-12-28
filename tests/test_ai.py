import json
from datetime import date, datetime

from nwa import ai
from nwa.model import CHI
from nwa.readers import READERS
from nwa.readers.ai_extract import date_on_page

PAGE = """<html><body><nav>Menu</nav><h1>Upcoming</h1>
<div>SoNA Masterworks III — Thursday, January 14 · 7:30pm — Walton Arts Center</div>
<script>var x = 'February 2';</script></body></html>"""


def test_unverified_date_dropped(monkeypatch):
    reply = json.dumps([
        {"title": "SoNA Masterworks III", "start": "2027-01-14T19:30", "venue": "Walton Arts Center", "town": "Fayetteville"},
        {"title": "Invented Gala", "start": "2027-02-02T18:00", "venue": "Nowhere"},
    ])
    monkeypatch.setattr(ai, "_complete", lambda system, user: reply)
    src = {"name": "sona", "url": "https://sona.example/events", "method": "ai", "town": "Fayetteville"}
    out = READERS["ai"](src, lambda url: PAGE, today=date(2027, 1, 1))
    assert [e.title for e in out] == ["SoNA Masterworks III"]
    assert out[0].source == "sona" and out[0].url == "https://sona.example/events"


def test_script_text_not_sent_to_model(monkeypatch):
    seen = {}

    def fake(system, user):
        seen["user"] = user
        return "[]"

    monkeypatch.setattr(ai, "_complete", fake)
    READERS["ai"]({"name": "s", "url": "u", "method": "ai"}, lambda url: PAGE, today=date(2027, 1, 1))
    assert "February 2" not in seen["user"] and "Menu" not in seen["user"]


def d(y, m, day):
    return datetime(y, m, day, 19, 30, tzinfo=CHI)


def test_date_on_page_forms():
    assert date_on_page("Doors open Jan. 14 at 7", d(2027, 1, 14))
    assert date_on_page("Date: 1/14/27", d(2027, 1, 14))
    assert date_on_page("Sunday, January 14th", d(2027, 1, 14))
    assert date_on_page("14 January 2027", d(2027, 1, 14))
    assert date_on_page("2027-01-14", d(2027, 1, 14))
    assert not date_on_page("January 15 and 1/15", d(2027, 1, 14))
    assert not date_on_page("Jan 140 seats", d(2027, 1, 14))


def test_classify_labels_valid(monkeypatch):
    monkeypatch.setattr(ai, "_complete", lambda s, u: json.dumps([
        {"exclude": False, "reason": "", "category": "Music"},
        {"exclude": True, "reason": "church event", "category": "Bogus"},
    ]))
    out = ai.classify([{"title": "a"}, {"title": "b"}])
    assert out[0]["category"] == "Music & Symphony"
    assert out[1]["category"] is None and out[1]["exclude"] is True


def test_bad_json_returns_empty(monkeypatch):
    monkeypatch.setattr(ai, "_complete", lambda s, u: "sorry, no")
    assert ai.extract_events("text", "src", date(2027, 1, 1)) == []
    assert ai.classify([{"title": "a"}]) == [{"exclude": False, "reason": "", "category": None}]


def test_client_uses_federation_without_key(monkeypatch):
    import anthropic
    seen = {}

    class Fake:
        def __init__(self, **kw):
            seen.update(kw)

    monkeypatch.setattr(anthropic, "Anthropic", Fake)
    monkeypatch.setattr(ai, "_client", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_FEDERATION_RULE_ID", "fdrl_x")
    ai._get_client()
    assert "api_key" not in seen


def test_client_uses_key_when_set(monkeypatch):
    import anthropic
    seen = {}

    class Fake:
        def __init__(self, **kw):
            seen.update(kw)

    monkeypatch.setattr(anthropic, "Anthropic", Fake)
    monkeypatch.setattr(ai, "_client", None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    ai._get_client()
    assert seen["api_key"] == "sk-test"


def test_classify_error_returns_blank(monkeypatch):
    def boom(s, u):
        raise RuntimeError("no credentials")
    monkeypatch.setattr(ai, "_complete", boom)
    assert ai.classify([{"title": "a"}]) == [{"exclude": False, "reason": "", "category": None}]


def test_classify_batches_large_lists(monkeypatch):
    calls = []

    def fake(s, u):
        n = len(json.loads(u))
        calls.append(n)
        return json.dumps([{"exclude": False, "reason": "", "category": "Sports"}] * n)

    monkeypatch.setattr(ai, "_complete", fake)
    out = ai.classify([{"title": str(i)} for i in range(100)])
    assert len(out) == 100 and all(o["category"] == "Sports" for o in out)
    assert max(calls) <= 40


def test_far_future_year_dropped_and_unverified_end_removed(monkeypatch):
    reply = json.dumps([
        {"title": "Concert", "start": "2028-01-14T19:30", "venue": "V"},
        {"title": "One Night", "start": "2027-01-14T19:30", "end": "2027-03-30", "venue": "V"},
    ])
    monkeypatch.setattr(ai, "_complete", lambda s, u: reply)
    out = READERS["ai"]({"name": "s", "url": "u", "method": "ai"}, lambda url: PAGE, today=date(2027, 1, 1))
    assert [e.title for e in out] == ["One Night"]
    assert out[0].end is None


def test_complete_sends_only_supported_arguments(monkeypatch):
    seen = {}

    class Msgs:
        def create(self, *, model, max_tokens, system, messages):
            seen.update(model=model, system=system)

            class R:
                content = []
            return R()

    class Client:
        messages = Msgs()

    monkeypatch.setattr(ai, "_client", Client())
    ai._complete("sys", "hello")
    assert seen["model"] == ai.MODEL


def test_truncated_array_keeps_complete_items(monkeypatch):
    cut = '```json\n[{"title": "A", "start": "2027-01-14T19:30"}, {"title": "B", "start": "2027-01-15T19:30"}, {"title": "C", "sta'
    monkeypatch.setattr(ai, "_complete", lambda s, u: cut)
    assert [e["title"] for e in ai.extract_events("t", "s", date(2027, 1, 1))] == ["A", "B"]


def test_classify_matches_results_by_index(monkeypatch):
    monkeypatch.setattr(ai, "_complete", lambda s, u: json.dumps([
        {"i": 2, "exclude": True, "reason": "kids", "category": None},
        {"i": 0, "exclude": False, "reason": "", "category": "Sports"},
    ]))
    out = ai.classify([{"title": "a"}, {"title": "b"}, {"title": "c"}])
    assert out[0]["category"] == "Sports"
    assert out[1] == {"exclude": False, "reason": "", "category": None}
    assert out[2]["exclude"] is True


def test_sorting_instructions_exclude_nightlife_and_define_clubs():
    s = ai.CLASSIFY_SYSTEM.lower()
    assert "nightclub" in s and "hobby" in s and "clubs & meetups" in s


def test_date_on_page_accepts_end_day_of_a_range():
    assert date_on_page("Expo, Feb. 12-13, 2027, at Rogers", d(2027, 2, 13))
    assert date_on_page("March 5 – 7", d(2027, 3, 7))
    assert date_on_page("Jan 9—11", d(2027, 1, 11))
    assert not date_on_page("Feb. 12-13, 2027", d(2027, 2, 14))
    assert not date_on_page("Feb. 12-130 seats", d(2027, 2, 13))


def test_range_end_kept_for_multi_day_event(monkeypatch):
    page = "<html><body><div>NWA Home &amp; Outdoor Living Expo, Feb. 12-13, 2027, at Rogers Convention Center</div></body></html>"
    reply = json.dumps([{"title": "NWA Home & Outdoor Living Expo", "start": "2027-02-12", "end": "2027-02-13", "all_day": True}])
    monkeypatch.setattr(ai, "_complete", lambda s, u: reply)
    out = READERS["ai"]({"name": "s", "url": "u", "method": "ai"}, lambda url: page, today=date(2027, 1, 1))
    assert len(out) == 1 and str(out[0].end).startswith("2027-02-13")


def test_extract_instructions_ask_for_range_end():
    assert "range" in ai.EXTRACT_SYSTEM and "last day" in ai.EXTRACT_SYSTEM
