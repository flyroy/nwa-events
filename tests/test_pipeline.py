import json
from datetime import date
from pathlib import Path

import yaml

from nwa.model import RawEvent
from nwa.pipeline import run

TODAY = date(2027, 1, 11)


def fake_readers():
    def cal(src, fetch, today):
        return [RawEvent("Christmas Cantata", "2027-01-20T19:00", venue="First Baptist Church", source=src["name"]),
                RawEvent("SoNA Masterworks III", "2027-01-14T19:30", venue="Walton Arts Center", town="Fayetteville", source=src["name"]),
                RawEvent("Old Thing", "2027-01-02T19:30", venue="X", source=src["name"])]

    def page(src, fetch, today):
        return [RawEvent("Masterworks III", "2027-01-14", all_day=True, venue="Walton Arts Center", town="Fayetteville", source=src["name"])]

    def ai(src, fetch, today):
        return [RawEvent("Big Rock Tour", "2027-02-03T20:00", venue="BOK Center", town="Tulsa", source=src["name"], category_hint="Music")]

    def broken(src, fetch, today):
        raise RuntimeError("HTTP 403")

    return {"ical": cal, "jsonld": page, "ai": ai, "broken": broken}


def setup(tmp_path, extra=None):
    cfg = tmp_path / "config"
    cfg.mkdir()
    sources = [
        {"name": "visit", "url": "u1", "method": "ical", "town": "Rogers", "enabled": True},
        {"name": "sona", "url": "u2", "method": "jsonld", "town": "Fayetteville", "venue": True, "enabled": True},
        {"name": "bok", "url": "u3", "method": "ai", "town": "Tulsa", "enabled": True},
        {"name": "off", "url": "u4", "method": "ical", "enabled": False},
        {"name": "tm-rogers", "method": "ticketmaster", "params": {}, "enabled": True},
    ] + (extra or [])
    (cfg / "sources.yaml").write_text(yaml.safe_dump({"sources": sources}))
    out = tmp_path / "data"
    out.mkdir()
    return cfg, out


def test_pipeline_end_to_end(tmp_path, monkeypatch):
    monkeypatch.delenv("TICKETMASTER_API_KEY", raising=False)
    cfg, out = setup(tmp_path)
    health = run(cfg, out, TODAY, fetch=lambda u: "", classify=lambda items: [], readers=fake_readers())
    data = json.loads((out / "events.json").read_text())
    titles = [e["title"] for e in data["events"]]
    assert "Christmas Cantata" not in titles and "Old Thing" not in titles
    assert sum("Masterworks" in t for t in titles) == 1
    sona = [e for e in data["events"] if "Masterworks" in e["title"]][0]
    assert sona["start"] == "2027-01-14T19:30" and sorted(sona["sources"]) == ["sona", "visit"]
    tulsa = [e for e in data["events"] if e["title"] == "Big Rock Tour"][0]
    assert tulsa["ring"] == "far"
    assert [e["start"] for e in data["events"]] == sorted(e["start"] for e in data["events"])
    assert all(e["first_seen"] == "2027-01-11" for e in data["events"])
    assert data["generated"].startswith("2027-01-11")
    assert health["sources"]["tm-rogers"]["status"] == "skipped"
    assert "off" not in health["sources"]
    assert not (out / "issue.md").exists()


def test_broken_source_writes_issue_and_stale(tmp_path, monkeypatch):
    cfg, out = setup(tmp_path, [{"name": "bad", "url": "u5", "method": "broken", "town": "Rogers", "enabled": True}])
    run(cfg, out, TODAY, fetch=lambda u: "", classify=lambda items: [], readers=fake_readers())
    data = json.loads((out / "events.json").read_text())
    assert data["stale"] == [{"name": "bad", "last_ok": None}]
    assert "HTTP 403" in (out / "issue.md").read_text()


def test_second_run_keeps_first_seen(tmp_path):
    cfg, out = setup(tmp_path)
    run(cfg, out, TODAY, fetch=lambda u: "", classify=lambda items: [], readers=fake_readers())
    run(cfg, out, date(2027, 1, 12), fetch=lambda u: "", classify=lambda items: [], readers=fake_readers())
    data = json.loads((out / "events.json").read_text())
    assert all(e["first_seen"] == "2027-01-11" for e in data["events"])


def test_render_sources_use_render_fetch(tmp_path):
    cfg, out = setup(tmp_path, [{"name": "amp", "url": "https://amp/cal", "method": "probe", "town": "Rogers", "render": True, "enabled": True}])
    used = {}

    def probe(src, fetch, today):
        used[src["name"]] = fetch(src["url"])
        return []

    readers = fake_readers() | {"probe": probe}
    run(cfg, out, TODAY, fetch=lambda u: "plain", render_fetch=lambda u: "rendered", classify=lambda i: [], readers=readers)
    assert used["amp"] == "rendered"
