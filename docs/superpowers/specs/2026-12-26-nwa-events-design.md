# NWA Events page: design

Date: 26 Dec 2026
Owner: Justin Leard (lives in Rogers, AR)
Status: draft for approval

## Intent

Justin often finds out about events in northwest Arkansas (the SoNA symphony, for example) only after they've happened. He wants one page that he keeps on his phone's home screen, listing upcoming events from as many local sources as possible, early enough to plan and buy tickets. Ideally that means 2–3 months ahead. Events that aren't announced that far out are fine; they should just appear once they are.

Success: when Justin opens the page, he sees what's coming up in the weeks and months ahead, can narrow it to the kinds of things he'd go to, and can pick a day, week or weekend to see what's happening then.

## Goals

- One mobile page, saved to the iPhone home screen, that lists upcoming events, earliest date first.
- Collect events automatically from as many sources as practical across northwest Arkansas, plus a farther-afield ring.
- Refresh once a week with no action from Justin.
- Cover at least the next ~90 days, and keep anything listed further out.

## Non-goals

- Not a ticketing site: no buying or reserving tickets on the page.
- No accounts, logins, or per-user server data. The only personal state is what each phone remembers locally (category choices, the farther-afield switch).
- No push notifications or emails to Justin about new events (the **New** tag on the page covers that).
- No hand-editing of the published page or its data.

## Anti-goals (failure even if it technically works)

- A page that quietly goes stale or empty because a source broke.
- A page cluttered with things Justin explicitly doesn't want: church events and young-children events.
- Duplicates: the same concert listed three times because three calendars carry it.
- Wrong dates or times that send him to an event on the wrong night.

## What Justin decided

### Content rules
- **Excluded entirely:** church events of any kind (services, fundraisers, church-hosted events), and events aimed at young children (story times, toddler classes, kids' camps, kids' classes). Family events adults would also enjoy (festivals, parades) stay.
- **Trivia nights are excluded** too.
- **Adult classes stay**, as their own category.
- **Long runs** (museum exhibitions and anything running more than ~2 weeks): shown in an "Ongoing" strip above the list for the selected dates, not as daily entries; flagged "closes soon" in their last two weeks.
- **Multi-day events** (festivals, multi-night shows): listed on each day they run.
- **Weekly repeats** (farmers markets, open mics and similar): one entry per selected period reading "Every Tuesday: …" rather than one per date. *(Claude's proposal; Justin didn't object.)*
- **Categories:** Music & Symphony; Theater & Comedy; Art & Museums; Festivals & Markets; Food & Drink; Sports; Outdoors; Talks & Classes.
- **Geography:**
  - *Northwest Arkansas* (shown by default): Bentonville, Rogers, Springdale, Fayetteville and the towns around them (Lowell, Siloam Springs, Bella Vista, Cave Springs, Pea Ridge, Prairie Grove, Elkins and similar).
  - *Farther afield* (shown only when the switch is on): Tulsa, Branson, Fort Smith, Eureka Springs.
- **Look-ahead:** the data covers ~90 days at least; events further out are kept and reachable through the calendar. The list always follows the calendar selection: it opens on the current week (as in the approved mockup), and the **Range** button starts at "next 90 days" so the whole window is one tap away. *(Claude's call, resolving the builder check.)*

### The page (approved mockup: layout B, updated)
Mockup: claude.ai artifact "NWA events layouts" (layout B with Day/Week/Weekend/Range and the farther-afield switch).

- **Header:** page name.
- **Category buttons** across the top (All plus each category); selection is remembered on the phone.
- **Date picker:** buttons for **Day**, **Week** (Sunday–Saturday), **Weekend** (Fri–Sun) and **Range**, above a **month calendar**. Dots mark days that have events (respecting the current category and farther-afield filters). Opens on the current week. Weeknight events count the same as weekend ones. Can move month to month across the whole data range.
- **Farther afield switch:** off by default. When on, Tulsa/Branson/Fort Smith/Eureka Springs events mix into the same date order, and calendar dots update. The phone remembers the switch.
- **Event list,** earliest first, grouped under date headings. Each event shows: time, name, venue, town, approximate miles from Rogers, category, and a **New** tag if it first appeared in the most recent refresh.
- **Tap an event:** opens the source/venue page (for tickets and details).
- **Add to calendar** button on each event: downloads a calendar entry (.ics) for the phone's calendar.
- **Installable to the home screen** (web app manifest + icon), works well at iPhone widths, readable in light and dark mode.

### Refresh
- Once a week, early Monday morning Central time.
- If a source fails or returns nothing unusual, the page keeps that source's events from the previous run, and a small, quiet note at the bottom of the page says the data for that source is from an earlier week.

### Approaches considered (Justin picked 3)

1. **A custom reader per source.** Free and predictable, but each site redesign breaks its reader, and messy sites take a lot of custom work, which limits coverage.
2. **AI reads every source.** Any site works; adding a source is just adding its address. Costs a few dollars a month in AI usage and occasionally gets a detail wrong.
3. **Hybrid (picked).** Read clean, structured data directly where it exists (Ticketmaster's free events API, venue calendar feeds (iCal), schema.org Event data embedded in pages). Use an AI model only for sites with no structured data, and for borderline classification (is this a kids' event? a church event? which category?). Weekly health check per source. Chosen because it gives the widest coverage at low cost with the fewest errors, and fixes live in the rules, not in hand edits.

A fourth option, a weekly scheduled Claude chat that researches and rebuilds the page, was dropped: less consistent run to run and harder to verify than a deterministic job.

## How it works

```mermaid
flowchart LR
  A[Weekly schedule<br>Mon early, Central] --> B[Read each source]
  B --> B1[Structured:<br>Ticketmaster API, iCal, schema.org JSON-LD]
  B --> B2[Unstructured:<br>page text to AI extractor]
  B1 --> C[Normalize to one event shape]
  B2 --> C
  C --> D[Rules: exclude church and kids,<br>categorize, NWA vs farther afield, miles]
  D --> E[Merge duplicates]
  E --> F[Compare with last run:<br>mark New, carry forward failed sources]
  F --> G[Write events data + rebuild page]
  G --> H[Publish to GitHub Pages]
  F --> I[Health report;<br>open a GitHub issue if a source broke]
```

### Hosting and accounts
- New **public** repo under the flyroy GitHub account (name: `nwa-events`, builder's call if taken), separate from the work repo flyroy/DCS. Site served by GitHub Pages at `https://flyroy.github.io/nwa-events/`.
- Weekly job runs as a scheduled GitHub Actions workflow (free for public repos). Each run commits the refreshed data, which also keeps the schedule from being auto-disabled for inactivity.
- **Secrets** (stored as GitHub Actions secrets, never in the repo): an Anthropic API key (for a small Claude model; Claude's call on provider) and a Ticketmaster Discovery API key. Justin creates these accounts and enters the keys himself; the builder gives him step-by-step directions naming each page and field.
- **Who sets up the repo:** Claude creates `flyroy/nwa-events` and turns on GitHub Pages, through Justin's linked Mac if it can; if not, Justin creates one empty repo by name and Claude does the rest. Claude then has push access to that repo for the weekly checks.
- **Problem alerts** go to GitHub only (an issue opened in the repo, which notifies Justin through GitHub), not email.

### Sources
The source list lives in one config file in the repo (name, URL, method: api / ical / jsonld / ai, default town, ring). Adding or removing a source is a config change. Starting list to evaluate (the builder confirms each one's best method, and drops any that can't be read reliably):

- **Ticketing / aggregators:** Ticketmaster (Discovery API, geo search around Rogers and around each farther-afield city), Eventbrite pages for the area, Visit Bentonville, Visit Rogers, Experience Fayetteville, Visit Springdale, downtown/main-street calendars (Downtown Rogers, Downtown Bentonville, Fayetteville), local news events calendars if readable.
- **Venues, NWA:** SoNA (Symphony of Northwest Arkansas), Walton Arts Center (incl. Walmart AMP), Crystal Bridges, the Momentary, TheatreSquared, Arkansas Public Theatre / Rogers Little Theater, Botanical Garden of the Ozarks, Fayetteville Public Library (adult programs), Razorback Athletics, George's Majestic Lounge, JJ's Live / other main music venues, Scott Family Amazeum (adult nights only; kids' events excluded by rule).
- **Farther afield:** BOK Center and Tulsa PAC (Tulsa), Branson show calendar, Fort Smith convention center / Temple Live, Eureka Springs events calendar.

### Event data shape (each event)
id, title, start (local date + time, America/Chicago), end (optional), all-day flag, venue, town, ring (nwa / far), miles from Rogers (approximate, by town or venue), category, url, sources it came from, first seen (date).

### Rules (all in code/config, never hand edits)
- **Exclusion:** church and young-children events are removed. Keyword and venue rules first; the AI classifier decides only unclear cases. A small override list in config (by title pattern or venue) lets a wrong call be fixed permanently.
- **Category:** from source hints (e.g. Ticketmaster genre), venue defaults (SoNA → Music & Symphony), keywords, then AI for the rest.
- **Ring and miles:** by town (lookup table of towns → ring + miles from Rogers).
- **Duplicates:** same date, similar title, same or nearby venue → one event; keep the best url (venue's own page first) and list all sources.
- **Past events** drop off; events beyond 90 days are kept.
- **New:** first seen in the latest run.

### Quality checks each run
- Per-source counts compared to the previous run; zero or a sharp drop marks the source as failed, and its previous events are carried forward.
- Every event must have a valid date in the future and a title; otherwise it's dropped and counted in the health report.
- AI-extracted dates are checked against the source text (the date string must appear on the page in some form), to catch made-up dates.
- If any source failed, open (or update) one GitHub issue listing what broke.

## Left to the builder
- Programming language, libraries, page framework (plain HTML/JS preferred to keep the page light), and visual styling within the approved mockup.
- Which AI model (a small, cheap one is enough) and prompt design.
- Exact keyword lists, duplicate-matching thresholds, and the town/miles table.
- Final source list after evaluating each one; which methods each uses.
- Exact Monday run time.

## Ongoing ownership
After launch, a weekly scheduled Claude task (Monday, after the run) reads the GitHub Actions result and the health issue, fixes failures in the rules or readers, pushes the fix, and gives Justin a short update; Justin doesn't need to monitor it. It needs push and issue access to `flyroy/nwa-events` only.
