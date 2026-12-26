# NWA Events Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A phone-friendly page of upcoming northwest Arkansas events, rebuilt every Monday by a GitHub Actions job that reads many sources, applies Justin's rules and publishes to GitHub Pages.

**Architecture:** A Python package (`nwa/`) reads each source with a reader chosen in `config/sources.yaml` (Ticketmaster API, iCal, schema.org JSON-LD, or AI extraction), normalizes to one `Event` shape, applies rules from `config/rules.yaml` and `config/towns.yaml`, merges duplicates, compares with the previous run (New tags, carry-forward for broken sources) and writes `site/data/events.json` plus `site/data/health.json`. A static page (`site/`) in plain HTML/JS reads that JSON. A scheduled workflow runs the pipeline, commits the data and deploys Pages.

**Tech Stack:** Python 3.12, requests, icalendar, recurring-ical-events, extruct (JSON-LD), beautifulsoup4, python-dateutil, rapidfuzz, PyYAML, anthropic SDK, pytest, responses (HTTP mocks). Page: plain HTML/CSS/ES modules, `node --test` for page logic. GitHub Actions + GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-26-nwa-events-design.md`

## Global Constraints

- Repo: public `flyroy/nwa-events`; site at `https://flyroy.github.io/nwa-events/`. Separate from flyroy/DCS.
- Timezone for every date and time: `America/Chicago`. Date-only values are local dates, never UTC.
- Excluded entirely: church events of any kind; events aimed at young children (story times, toddler classes, kids' camps, kids' classes); trivia nights. Family events adults would enjoy (festivals, parades) stay.
- Categories, exact labels and order: `Music & Symphony`, `Theater & Comedy`, `Art & Museums`, `Festivals & Markets`, `Food & Drink`, `Sports`, `Outdoors`, `Talks & Classes`.
- Rings: `nwa` = Bentonville, Rogers, Springdale, Fayetteville and surrounding towns (Lowell, Siloam Springs, Bella Vista, Cave Springs, Pea Ridge, Prairie Grove, Elkins and similar); `far` = Tulsa, Branson, Fort Smith, Eureka Springs. Anything outside both rings is dropped.
- Data window: at least 90 days ahead; events further out are kept. Past events drop.
- Event kinds: `single`; `multi_day` (listed on each day it runs); `ongoing` (runs more than 14 days; shown in the Ongoing strip, "closes soon" in its last 14 days); `weekly` (one entry per selected period: "Every <Weekday>: …").
- New = first seen in the latest run.
- Refresh: weekly, Monday early morning Central (cron `0 10 * * 1` UTC = 4–5 am Central).
- Secrets (GitHub Actions): `ANTHROPIC_API_KEY`, `TICKETMASTER_API_KEY`. Never in the repo, never in logs.
- AI model: a small Claude model (`claude-haiku-5-5`), only for sources with method `ai` and for unclear classification.
- Problem alerts: one GitHub issue titled `Source health` opened/updated by the workflow; no email.
- No hand edits to `site/data/`. Every fix goes into config or code.
- Page copy: plain words; no "From X to Y" phrasing.

## Review Focus

1. **Daylight saving change (14 Mar 2027):** a 7:30 pm event on 20 Mar shows 7:30 pm, not 6:30 or 8:30. Test in Task 1 (`test_dst_local_time`).
2. **A source changes its layout and returns zero events:** the page keeps last week's events for it and lists it as out of date; never an empty page. Test in Task 6 (`test_zero_count_carries_forward`).
3. **AI returns a date not on the page:** that event is dropped. Test in Task 3 (`test_unverified_date_dropped`).
4. **All-day events (no time):** shown as "All day", sorted before timed events that day. Test in Task 8 (`all-day sorts first`).
5. **Same show, different titles across sources** ("Masterworks III" at Walton Arts Center from Ticketmaster vs "SoNA Masterworks III: Brahms" from the SoNA site): merged into one, venue's own URL kept. Test in Task 5 (`test_merges_title_variants`).

---

## File Structure

```
config/sources.yaml        # one entry per source: name, url, method, town, ring, enabled
config/rules.yaml          # exclusion keywords/venues, category keywords, venue→category, overrides
config/towns.yaml          # town → ring, miles from Rogers
nwa/model.py               # Event dataclass, parsing helpers, ids
nwa/geo.py                 # town lookup (ring, miles)
nwa/readers/__init__.py    # READERS registry: method name → read(source) -> list[RawEvent]
nwa/readers/ical.py
nwa/readers/jsonld.py
nwa/readers/ticketmaster.py
nwa/readers/ai_extract.py
nwa/ai.py                  # thin Claude client wrapper (extract, classify); mockable
nwa/rules.py               # exclude, categorize, kind detection
nwa/dedupe.py
nwa/state.py               # previous-run compare: first_seen, carry-forward, health
nwa/pipeline.py            # run() orchestrator; CLI entry `python -m nwa`
site/index.html, site/style.css, site/app.js, site/logic.js, site/manifest.webmanifest, site/icon-512.png
site/data/events.json, site/data/health.json   # generated
.github/workflows/refresh.yml
tests/ (pytest) and site/tests/logic.test.js (node --test)
tests/fixtures/            # saved sample responses per reader
```

---

### Task 1: Repo, Event model, towns

**Files:**
- Create: `pyproject.toml`, `README.md`, `.gitignore`, `nwa/__init__.py`, `nwa/model.py`, `nwa/geo.py`, `config/towns.yaml`
- Test: `tests/test_model.py`, `tests/test_geo.py`

**Interfaces:**
- Produces:
  - `RawEvent` dataclass: `title: str, start: str, end: str|None, all_day: bool, venue: str|None, town: str|None, url: str|None, description: str, source: str, category_hint: str|None`
  - `Event` dataclass: `id, title, start: datetime (tz-aware Chicago), end: datetime|None, all_day: bool, venue, town, ring: "nwa"|"far", miles: int, category: str, url, sources: list[str], first_seen: str (YYYY-MM-DD), kind: "single"|"multi_day"|"ongoing"|"weekly", weekday: int|None (0=Mon)`
  - `parse_local(value: str) -> tuple[datetime, bool]` (returns Chicago-aware datetime and all_day flag; date-only → midnight local, all_day True; "Z"/offset strings converted to Chicago)
  - `event_id(title: str, start: datetime, venue: str|None) -> str` (stable sha1 of normalized title + local date + normalized venue, first 12 hex)
  - `Event.to_json() -> dict` (start/end as local ISO without offset, e.g. `2027-03-20T19:30`; all-day as `2027-03-20`)
  - `geo.lookup(town: str|None) -> tuple[str, int]|None` (ring, miles; case/punctuation-insensitive; aliases like "Fayetteville, AR")

- [ ] **Step 1:** Create the local repo at `/home/claude/nwa-events` (`git init -b main`), `pyproject.toml` with the dependencies above and `[project.scripts] nwa = "nwa.pipeline:main"`, `.gitignore` (`.venv/`, `__pycache__/`, `.superpowers/`).
- [ ] **Step 2: Write failing tests**

```python
def test_dst_local_time():
    dt, all_day = parse_local("2027-03-20T19:30:00")
    assert (dt.hour, dt.minute, all_day) == (19, 30, False)
    assert dt.tzinfo.key == "America/Chicago"

def test_utc_converted():
    dt, _ = parse_local("2027-01-15T01:30:00Z")
    assert dt.isoformat().startswith("2027-01-14T19:30")

def test_date_only_is_local_all_day():
    dt, all_day = parse_local("2027-02-06")
    assert all_day and dt.date().isoformat() == "2027-02-06"

def test_event_id_stable():
    a = event_id("SoNA  Masterworks III", datetime(2027,1,14,19,30,tzinfo=CHI), "Walton Arts Center")
    b = event_id("sona masterworks iii", datetime(2027,1,14,20,0,tzinfo=CHI), "walton arts center")
    assert a == b and len(a) == 12

def test_geo():
    assert lookup("Rogers") == ("nwa", 0)
    assert lookup("Fayetteville, AR")[0] == "nwa"
    assert lookup("Tulsa")[0] == "far"
    assert lookup("Little Rock") is None
```

- [ ] **Step 3:** Run `pytest tests/test_model.py tests/test_geo.py -v` → FAIL (import errors).
- [ ] **Step 4:** Implement `nwa/model.py` and `nwa/geo.py`; write `config/towns.yaml` with every town in Global Constraints plus Johnson, Centerton, Gentry, Gravette, Goshen, Farmington, Tontitown, Garfield, West Fork; miles are road miles from Rogers rounded to 5 (Rogers 0).
- [ ] **Step 5:** Run tests → PASS.
- [ ] **Step 6:** Commit `add event model and town lookup`.

---

### Task 2: Structured readers (iCal, JSON-LD, Ticketmaster)

**Files:**
- Create: `nwa/readers/__init__.py`, `nwa/readers/ical.py`, `nwa/readers/jsonld.py`, `nwa/readers/ticketmaster.py`
- Test: `tests/test_readers.py`, fixtures `tests/fixtures/sample.ics`, `tests/fixtures/jsonld_page.html`, `tests/fixtures/tm_page1.json`

**Interfaces:**
- Consumes: `RawEvent`
- Produces: `READERS: dict[str, Callable[[dict, Fetcher], list[RawEvent]]]` keyed `"ical" | "jsonld" | "ticketmaster" | "ai"`; `Fetcher = Callable[[str], str]` (GET with a 20 s timeout and a plain User-Agent `nwa-events (+https://flyroy.github.io/nwa-events/)`). Source dict keys: `name, url, method, town, ring, params`.

- [ ] **Step 1: Write failing tests** (fixtures loaded through a fake fetcher):
  - `test_ical_expands_recurrence`: fixture with one weekly RRULE event and one single event → reader returns each occurrence in the next 120 days as separate `RawEvent`s with `source == "test"`.
  - `test_jsonld_events`: page with two `@type: Event` (one nested in `@graph`, one `MusicEvent`) → 2 events, `venue` from `location.name`, `town` from `location.address.addressLocality`.
  - `test_ticketmaster_pages`: two-page fixture → all events read; `category_hint` from `classifications[0].segment.name`; `url` from `url`; uses `apikey` from env `TICKETMASTER_API_KEY` and query `latlong`, `radius`, `unit=miles`, `startDateTime`, `endDateTime` (now → +180 days), `size=200`; stops at `size*page >= 1000`.
  - `test_ticketmaster_missing_key_raises`: no env key → `ReaderError`.
- [ ] **Step 2:** Run `pytest tests/test_readers.py -v` → FAIL.
- [ ] **Step 3:** Implement the three readers and the registry (`ai` registered in Task 3). Ticketmaster source `params` carry `latlong` and `radius` (one source entry for Rogers r=40, one per far city r=15).
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5:** Commit `add ical, json-ld and ticketmaster readers`.

---

### Task 3: AI extraction reader and AI classifier

**Files:**
- Create: `nwa/ai.py`, `nwa/readers/ai_extract.py`
- Test: `tests/test_ai.py`

**Interfaces:**
- Produces:
  - `ai.extract_events(page_text: str, source_name: str, today: date) -> list[dict]` (calls Claude with a JSON-only schema: title, start, end, all_day, venue, town, url, description)
  - `ai.classify(items: list[dict]) -> list[dict]` (batch; each result `{exclude: bool, reason: str, category: str}` using the exact category labels)
  - `readers.ai_extract.read(source, fetch) -> list[RawEvent]`: fetch page, strip to text with BeautifulSoup (drop script/style/nav/footer), cap at 60k characters, call `extract_events`, keep only events whose date passes `date_on_page(text, start)`.
  - `date_on_page(text: str, start: datetime) -> bool`: true if the page contains the date in any common form (e.g. `Jan 14`, `January 14`, `1/14`, `14 January`, `2027-01-14`, weekday + day number).
- The Anthropic client is created lazily from `ANTHROPIC_API_KEY`; tests inject a fake.

- [ ] **Step 1: Write failing tests**
  - `test_unverified_date_dropped`: fake model returns two events, one dated Jan 14 (on page "Thursday, January 14 · 7:30pm") and one dated Feb 2 (not on page) → reader returns only the Jan 14 event.
  - `test_date_on_page_forms`: True for "Jan. 14", "1/14/27", "January 14th"; False when only "January 15" appears.
  - `test_classify_labels_valid`: fake response with category "Music" is mapped to the nearest exact label (`Music & Symphony`); unknown label → `None` (left for rules).
  - `test_bad_json_returns_empty`: model returns non-JSON → `[]` and a logged warning, no exception.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Model `claude-haiku-5-5`, temperature 0, max 4096 output tokens; one retry on 429/5xx.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `add ai extraction reader and classifier`.

---

### Task 4: Rules (exclusion, category, ring, kind)

**Files:**
- Create: `nwa/rules.py`, `config/rules.yaml`
- Test: `tests/test_rules.py`

**Interfaces:**
- Consumes: `RawEvent`, `geo.lookup`, `ai.classify`
- Produces: `apply_rules(raws: list[RawEvent], source_defaults: dict[str, dict], classify=ai.classify) -> tuple[list[Event], list[dict]]` (kept events, dropped records `{title, source, reason}`); `detect_kind(group: list[Event]) -> str`.
- `config/rules.yaml` keys: `exclude_keywords.church`, `exclude_keywords.kids`, `exclude_keywords.trivia`, `exclude_venues`, `keep_keywords` (e.g. "adults only", "21+", "family festival"), `category_keywords` (label → list), `venue_category` (venue → label), `overrides` (list of `{match: regex on title, venue: optional, exclude: bool | category: label}`).

Order: overrides → exclude keywords/venues → keep keywords → venue category → source `category_hint` map → category keywords → `classify()` only for events still unclear (no category, or a kids/church keyword together with a keep keyword). Town from event, else source default town; ring/miles from `geo.lookup`; no match → dropped with reason `outside area`. Kind: duration > 14 days → `ongoing`; 2–14 days → `multi_day`; same normalized title + venue on the same weekday in ≥3 consecutive weeks → collapse to one `weekly` event with `weekday`, `start` = first date, `end` = last date.

- [ ] **Step 1: Write failing tests**
  - `test_excludes_church`: "Christmas Cantata at First Baptist Church" → dropped, reason contains `church`.
  - `test_excludes_kids`: "Toddler Story Time" and "Kids Summer Art Camp" → dropped.
  - `test_excludes_trivia`: "Tuesday Trivia Night" → dropped.
  - `test_keeps_family_festival`: "Rogers Family Fall Festival" → kept, category `Festivals & Markets`.
  - `test_keeps_adult_class`: "Adult Wheel-Throwing Pottery Class" → kept, `Talks & Classes`.
  - `test_venue_category`: venue "Walton Arts Center" with title "SoNA Masterworks III" → `Music & Symphony`.
  - `test_override_wins`: override `{match: "Amazeum After Dark", category: "Talks & Classes"}` keeps an Amazeum adult night.
  - `test_outside_area_dropped`: town "Little Rock" → dropped `outside area`.
  - `test_kind_ongoing`, `test_kind_multi_day`, `test_kind_weekly_collapse` (4 Saturday farmers markets → one `weekly`, `weekday == 5`).
  - `test_classify_only_unclear`: fake `classify` records calls; a clearly categorized event never reaches it.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `apply_rules`, `detect_kind`; write `config/rules.yaml` with starter lists.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `add rules for exclusion, categories, area and kinds`.

---

### Task 5: Duplicate merge

**Files:**
- Create: `nwa/dedupe.py`
- Test: `tests/test_dedupe.py`

**Interfaces:**
- Produces: `merge(events: list[Event], venue_sources: set[str]) -> list[Event]`. Duplicates: same local date, same or matching venue (normalized, or one missing and same town), and `rapidfuzz.fuzz.token_set_ratio(normalized titles) >= 80`. The merged event keeps the earliest time if one is missing, the union of `sources`, and the URL from a source in `venue_sources` (venue's own site) when present, else the first non-Ticketmaster URL, else Ticketmaster.

- [ ] **Step 1: Write failing tests**
  - `test_merges_title_variants`: "Masterworks III" (ticketmaster, Walton Arts Center, 7:30 pm) + "SoNA Masterworks III: Brahms" (sona site, Walton Arts Center, all day) → one event, time 19:30, URL from sona, sources both.
  - `test_different_days_not_merged`: same title on Jan 14 and Jan 16 → two.
  - `test_different_venues_not_merged`: "Jazz Night" at two venues same day → two.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `add duplicate merge`.

---

### Task 6: Run state (New, carry-forward, health)

**Files:**
- Create: `nwa/state.py`
- Test: `tests/test_state.py`

**Interfaces:**
- Consumes: previous `site/data/events.json` and `site/data/health.json` (may be absent)
- Produces:
  - `carry_forward(results: dict[str, list[RawEvent]|Exception], prev_health: dict, prev_events: list[dict], today: date) -> tuple[dict[str, list[RawEvent]], dict]` — a source fails when it raised, returned 0, or returned < 40% of its previous count (previous ≥ 5). Failed sources get their previous future events back; health records `{name, status: "ok"|"failed", count, prev_count, last_ok, error}`.
  - `stamp_first_seen(events: list[Event], prev_events: list[dict], today: date) -> None` — keeps previous `first_seen` by id; new ids get `today`.
  - `issue_body(health: dict) -> str|None` — Markdown list of failed sources with error and last good date; `None` when all ok.
- Previous events must carry `sources`, so carry-forward restores per source.

- [ ] **Step 1: Write failing tests**
  - `test_zero_count_carries_forward`: source had 12 events last run, returns 0 → its 12 future events restored, status `failed`, `last_ok` unchanged.
  - `test_exception_carries_forward`.
  - `test_sharp_drop_fails`: 20 → 5 → failed; 20 → 15 → ok.
  - `test_first_seen_kept_and_new`.
  - `test_past_events_not_restored`.
  - `test_issue_body_none_when_ok`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `add run state: new tags, carry-forward, health`.

---

### Task 7: Pipeline, source list and first real run

**Files:**
- Create: `nwa/pipeline.py`, `nwa/__main__.py`, `config/sources.yaml`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything above
- Produces: `run(config_dir: Path, out_dir: Path, today: date, fetch: Fetcher, classify=ai.classify) -> dict` (returns health); writes `out_dir/events.json` = `{"generated": "<local ISO>", "events": [Event.to_json()...] sorted by start, "stale": [{"name", "last_ok"}]}` and `out_dir/health.json`; writes `out_dir/issue.md` only when `issue_body` is not `None`. `main()` runs with real fetch for today (Chicago) and `site/data`.
- Each source is read independently; one source raising never stops the run.

- [ ] **Step 1: Write failing test** `test_pipeline_end_to_end`: three fake sources (ical, jsonld, ai with fake model) including a church event, a duplicate across two sources and one far-ring event → events.json has the expected count, no church event, one merged event, the far event with `ring == "far"`, sorted by start, every event has `first_seen`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5: Evaluate the source list.** For each source in the spec's starting list, open its events page (WebFetch / browser) and pick the method in this order: ticketmaster → ical feed → JSON-LD present in page → ai. Record in `config/sources.yaml` with `name, url, method, town, ring, enabled: true`; disable (`enabled: false`, with a `note:`) any that block automated reads or show no events. Add Ticketmaster entries: Rogers `36.3320,-94.1185` r=40; Tulsa, Branson, Fort Smith r=15; Eureka Springs covered by its own calendar.
- [ ] **Step 6: Live run** with real keys locally if available (else in the workflow in Task 9): `python -m nwa` → check health.json: at least 15 sources `ok`, events.json has ≥ 150 events, spot-check 10 events against their source pages (date, time, venue). Fix problems in rules/config, not output.
- [ ] **Step 7:** Commit `add pipeline and source list` (include generated `site/data/*.json`).

---

### Task 8: The page

**Files:**
- Create: `site/index.html`, `site/style.css`, `site/logic.js` (pure functions, ES module), `site/app.js` (DOM), `site/manifest.webmanifest`, `site/icon-512.png`, `site/icon-180.png`
- Test: `site/tests/logic.test.js` (`node --test site/tests`)

**Interfaces:**
- Consumes: `site/data/events.json` (shape from Task 7)
- Produces (`logic.js`):
  - `range(mode: "day"|"week"|"weekend"|"range", anchor: "YYYY-MM-DD", end?: string) -> {from, to}` (week = Sun–Sat containing anchor; weekend = Fri–Sun of that week; range default = today + 89 days)
  - `visible(events, {from, to, categories: Set, far: bool}) -> {days: [{date, items}], ongoing: [...]}` — multi_day expanded onto every day in range; weekly shown once in the first day it occurs in range with label `Every <Weekday>`; ongoing goes to `ongoing` with `closesSoon` when end ≤ to-be-viewed day + 14; items sorted all-day first, then by time.
  - `dotDays(events, month: "YYYY-MM", filters) -> Set<"YYYY-MM-DD">`
  - `ics(event) -> string` (VEVENT with TZID America/Chicago; all-day as DATE)
- Page behavior (approved mockup, layout B): header "NWA Events"; category chips (All + 8 labels); Day/Week/Weekend/Range buttons; month calendar with dots, prev/next month across the data range; opens on current week; Farther afield switch (off by default) with "Tulsa · Branson · Fort Smith · Eureka Springs"; Ongoing strip; list grouped by date; each event shows time (or "All day"), title, venue, town · miles, category, New tag when `first_seen == generated date`; tap opens `url` in a new tab; "Add to calendar" downloads the .ics via a Blob link; footer shows "Updated <date>" and, if `stale` is non-empty, "Some listings from <names> are from an earlier week." Category choices, the switch and last mode stored in localStorage inside try/catch; page works without it. Light and dark mode, 44px tap targets, works at 360px wide. Manifest + apple-touch-icon so it installs to the home screen.

- [ ] **Step 1: Write failing tests** in `logic.test.js`:
  - `week range is Sun–Sat`: `range("week","2027-01-13")` → `{from:"2027-01-10", to:"2027-01-16"}`.
  - `weekend range`: `range("weekend","2027-01-13")` → `2027-01-15`..`2027-01-17`.
  - `multi_day expands`: festival Jan 15–17 appears under all three days.
  - `weekly once per range`: Saturday market in a 3-week range appears once, label `Every Saturday`.
  - `ongoing strip and closes soon`.
  - `far hidden by default`: far event excluded when `far:false`, present when `true`.
  - `all-day sorts first`.
  - `dots respect filters`.
  - `ics uses local time`: contains `DTSTART;TZID=America/Chicago:20270320T193000`.
- [ ] **Step 2:** Run `node --test site/tests` → FAIL. **Step 3:** Implement `logic.js`. **Step 4:** Run → PASS.
- [ ] **Step 5:** Build `index.html`, `style.css`, `app.js` against the real `events.json`; serve with `python -m http.server -d site` and check in a browser at 390×844 and 360 wide, light and dark: switch, chips, each date mode, month paging, Add to calendar, tap-through.
- [ ] **Step 6:** Commit `add events page`.

---

### Task 9: Workflow, publish, secrets, weekly check

**Files:**
- Create: `.github/workflows/refresh.yml`, `.github/workflows/test.yml`

**Interfaces:**
- Consumes: `python -m nwa`, `site/`, `site/data/issue.md`

- [ ] **Step 1:** `test.yml`: on push/PR, run `pytest` and `node --test site/tests`.
- [ ] **Step 2:** `refresh.yml`: `on: schedule: - cron: "0 10 * * 1"` and `workflow_dispatch`; permissions `contents: write, pages: write, id-token: write, issues: write`; steps: checkout, setup Python 3.12, install, `python -m nwa` with the two secrets as env, commit `site/data` if changed (message `weekly refresh <date>`, author `nwa-events bot`), upload `site/` and deploy with `actions/deploy-pages`; if `site/data/issue.md` exists, create or update the open issue titled `Source health` (else close it if open) using `gh`.
- [ ] **Step 3:** Create the public repo `flyroy/nwa-events` (through Justin's linked Mac with `gh repo create flyroy/nwa-events --public`, else ask Justin to create it empty) and push `main`. Enable Pages with source "GitHub Actions".
- [ ] **Step 4:** Give Justin the exact steps to add `ANTHROPIC_API_KEY` and `TICKETMASTER_API_KEY` (repo → Settings → Secrets and variables → Actions → New repository secret). Wait for him to confirm.
- [ ] **Step 5:** Trigger `refresh.yml` with `workflow_dispatch`; confirm the run succeeded, the page loads at `https://flyroy.github.io/nwa-events/`, events.json is current, and the issue state matches health. Open the page at phone width and check it.
- [ ] **Step 6:** Create the weekly scheduled Claude task (Mondays ~7 am Central): read the latest `refresh.yml` run and the `Source health` issue for `flyroy/nwa-events`, fix failing sources in config/code with tests, push, and send Justin a two-line update. Tell Justin what access it needs.
- [ ] **Step 7:** Commit `add weekly refresh workflow`; push.
