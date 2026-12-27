"""Weekly run: read every source, apply rules, merge, compare with last run, write the page data."""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

from . import ai
from .dedupe import merge
from .model import CHI, Event
from .readers import READERS, http_fetch
from .rules import apply_rules, load_rules
from .state import carry_forward, issue_body, stamp_first_seen, on_venue

log = logging.getLogger("nwa")
ROOT = Path(__file__).resolve().parent.parent


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _still_on(ev: Event, today: date) -> bool:
    if ev.kind == "weekly":
        ev.dates = [d for d in ev.dates if d >= today.isoformat()]
        return bool(ev.dates)
    last = (ev.end or ev.start).astimezone(CHI).date()
    return last >= today


def run(config_dir: Path, out_dir: Path, today: date, fetch=http_fetch, classify=ai.classify, readers=None,
        render_fetch=None) -> dict:
    readers = readers or READERS
    sources = [s for s in yaml.safe_load((Path(config_dir) / "sources.yaml").read_text())["sources"]
               if s.get("enabled", True)]
    out_dir = Path(out_dir)
    prev = _load_json(out_dir / "events.json", {"events": []})
    prev_health = _load_json(out_dir / "health.json", {"sources": {}})

    results, skipped = {}, {}
    for src in sources:
        if src["method"] == "ticketmaster" and not os.environ.get("TICKETMASTER_API_KEY"):
            skipped[src["name"]] = {"status": "skipped", "count": 0, "good_count": 0, "last_ok": None,
                                    "error": "TICKETMASTER_API_KEY not set"}
            continue
        try:
            f = (render_fetch or _default_render) if src.get("render") else fetch
            results[src["name"]] = readers[src["method"]](src, f, today)
            log.info("%s: %d events", src["name"], len(results[src["name"]]))
        except Exception as exc:  # one broken source never stops the run
            log.warning("%s failed: %s", src["name"], exc)
            results[src["name"]] = exc

    kept_prev = on_venue(prev["events"], {s["name"]: s["only_venue"] for s in sources if s.get("only_venue")})
    raws_by_source, health = carry_forward(results, prev_health, kept_prev, today,
                                           may_be_empty={s["name"] for s in sources if s.get("may_be_empty")})
    health["sources"].update(skipped)

    rules_file = Path(config_dir) / "rules.yaml"
    rules = load_rules(str(rules_file)) if rules_file.exists() else load_rules()
    defaults = {s["name"]: {"town": s.get("town"), "category": s.get("category")} for s in sources}
    all_raws = [r for rs in raws_by_source.values() for r in rs]
    events, dropped = apply_rules(all_raws, defaults, classify=classify, rules=rules)
    events = [e for e in events if _still_on(e, today)]
    events = merge(events, venue_sources={s["name"] for s in sources if s.get("venue")},
                   roundups={s["name"] for s in sources if s.get("roundup")},
                   aggregators={s["name"] for s in sources if s.get("aggregator")})
    stamp_first_seen(events, prev["events"], today)

    labels = {s["name"]: s.get("label", s["name"]) for s in sources}
    stale = [{"name": labels.get(n, n), "last_ok": s.get("last_ok")}
             for n, s in sorted(health["sources"].items()) if s["status"] == "failed"]
    generated = datetime.now(CHI).replace(year=today.year, month=today.month, day=today.day)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "events.json").write_text(json.dumps(
        {"generated": generated.strftime("%Y-%m-%dT%H:%M"), "events": [e.to_json() for e in events], "stale": stale},
        indent=1, ensure_ascii=False))
    health["generated"] = generated.strftime("%Y-%m-%dT%H:%M")
    health["event_count"] = len(events)
    health["dropped"] = dropped
    (out_dir / "health.json").write_text(json.dumps(health, indent=1, ensure_ascii=False))
    body = issue_body(health)
    issue = out_dir / "issue.md"
    if body:
        issue.write_text(body)
    elif issue.exists():
        issue.unlink()
    return health


def _default_render(url: str) -> str:
    from .render import render_fetch

    return render_fetch(url)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        health = run(ROOT / "config", ROOT / "site" / "data", datetime.now(CHI).date())
    finally:
        from .render import close

        close()
    ok = sum(1 for s in health["sources"].values() if s["status"] == "ok")
    log.info("done: %d events, %d/%d sources ok", health["event_count"], ok, len(health["sources"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
