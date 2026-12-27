from datetime import date, datetime

from nwa.model import CHI, Event, RawEvent
from nwa.state import carry_forward, issue_body, stamp_first_seen

TODAY = date(2027, 1, 11)


def raws(n, source="a"):
    return [RawEvent(title=f"E{i}", start=f"2027-02-{i + 1:02d}T19:00", source=source) for i in range(n)]


def prev_event(i, source="a", start="2027-02-01T19:00", **kw):
    d = {"id": f"id{i}", "title": f"P{i}", "start": start, "end": None, "all_day": False, "venue": "V",
         "town": "Rogers", "ring": "nwa", "miles": 0, "category": "Music & Symphony", "url": "u",
         "sources": [source], "first_seen": "2027-01-04", "kind": "single", "weekday": None, "dates": []}
    d.update(kw)
    return d


def health(name, count, status="ok", last_ok="2027-01-04"):
    return {"sources": {name: {"status": status, "count": count, "good_count": count, "last_ok": last_ok, "error": None}}}


def test_zero_count_carries_forward():
    prev = [prev_event(i) for i in range(12)]
    out, h = carry_forward({"a": []}, health("a", 12), prev, TODAY)
    assert len(out["a"]) == 12
    s = h["sources"]["a"]
    assert s["status"] == "failed" and s["last_ok"] == "2027-01-04" and s["count"] == 0
    assert out["a"][0].category_hint == "Music & Symphony"


def test_exception_carries_forward():
    out, h = carry_forward({"a": RuntimeError("boom")}, health("a", 3), [prev_event(1)], TODAY)
    assert len(out["a"]) == 1 and h["sources"]["a"]["status"] == "failed"
    assert "boom" in h["sources"]["a"]["error"]


def test_sharp_drop_fails():
    _, h = carry_forward({"a": raws(5)}, health("a", 20), [], TODAY)
    assert h["sources"]["a"]["status"] == "failed"
    out, h = carry_forward({"a": raws(15)}, health("a", 20), [], TODAY)
    assert h["sources"]["a"]["status"] == "ok" and h["sources"]["a"]["last_ok"] == "2027-01-11"
    assert len(out["a"]) == 15 and h["sources"]["a"]["good_count"] == 15


def test_failed_keeps_good_count_for_next_week():
    _, h = carry_forward({"a": []}, health("a", 20), [], TODAY)
    assert h["sources"]["a"]["good_count"] == 20


def test_new_source_with_no_history_ok():
    out, h = carry_forward({"b": raws(4, "b")}, {"sources": {}}, [], TODAY)
    assert h["sources"]["b"]["status"] == "ok" and len(out["b"]) == 4


def test_past_events_not_restored():
    prev = [prev_event(1, start="2027-01-05T19:00"), prev_event(2, start="2027-02-05T19:00")]
    out, _ = carry_forward({"a": []}, health("a", 2), prev, TODAY)
    assert [r.title for r in out["a"]] == ["P2"]


def test_weekly_restored_as_each_date():
    prev = [prev_event(1, start="2027-01-02T08:00", kind="weekly", weekday=5,
                       dates=["2027-01-02", "2027-01-09", "2027-01-16", "2027-01-23"])]
    out, _ = carry_forward({"a": []}, health("a", 4), prev, TODAY)
    assert [r.start for r in out["a"]] == ["2027-01-16T08:00", "2027-01-23T08:00"]


def test_ongoing_restored_while_running():
    prev = [prev_event(1, start="2026-12-01", end="2027-03-01", all_day=True, kind="ongoing")]
    out, _ = carry_forward({"a": []}, health("a", 1), prev, TODAY)
    assert out["a"][0].end == "2027-03-01"


def test_first_seen_kept_and_new():
    e1 = Event("id1", "A", datetime(2027, 2, 1, 19, tzinfo=CHI), None, False, None, "Rogers", "nwa", 0, "Sports", None)
    e2 = Event("id9", "B", datetime(2027, 2, 2, 19, tzinfo=CHI), None, False, None, "Rogers", "nwa", 0, "Sports", None)
    stamp_first_seen([e1, e2], [prev_event(1)], TODAY)
    assert e1.first_seen == "2027-01-04" and e2.first_seen == "2027-01-11"


def test_issue_body_none_when_ok():
    assert issue_body(health("a", 3)) is None


def test_issue_body_lists_failed():
    body = issue_body({"sources": {"a": {"status": "failed", "count": 0, "good_count": 9, "last_ok": "2027-01-04", "error": "HTTP 403"}}})
    assert "a" in body and "HTTP 403" in body and "2027-01-04" in body


def test_may_be_empty_source_with_nothing_upcoming_is_ok():
    out, h = carry_forward({"a": []}, health("a", 0, status="failed", last_ok=None), [], TODAY,
                           may_be_empty={"a"})
    assert out["a"] == []
    s = h["sources"]["a"]
    assert s["status"] == "ok" and s["error"] is None and s["count"] == 0 and s["last_ok"] == TODAY.isoformat()


def test_may_be_empty_source_still_fails_when_listed_events_vanish():
    prev = [prev_event(1)]
    out, h = carry_forward({"a": []}, health("a", 1), prev, TODAY, may_be_empty={"a"})
    assert len(out["a"]) == 1 and h["sources"]["a"]["status"] == "failed"


def test_off_venue_leftovers_are_not_carried_forward():
    from nwa.state import on_venue
    prev = [prev_event(1, venue=None), prev_event(2, venue="NWA Convention Center")]
    kept = on_venue(prev, {"a": "Convention"})
    assert [e["id"] for e in kept] == ["id2"]
