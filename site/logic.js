// Pure page logic: date ranges, which events show, calendar dots, calendar files.
// Dates are "YYYY-MM-DD" strings in America/Chicago; all arithmetic is on calendar days.

const DAY = 86400000;
export const CATEGORIES = ["Music & Symphony", "Theater & Comedy", "Art & Museums", "Festivals & Markets", "Food & Drink", "Sports", "Outdoors", "Talks & Classes", "Clubs & Meetups", "City Meetings"];
export const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

const toUTC = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
const fromUTC = (t) => new Date(t).toISOString().slice(0, 10);
export const addDays = (d, n) => fromUTC(toUTC(d) + n * DAY);
export const dow = (d) => new Date(toUTC(d)).getUTCDay(); // 0 = Sunday
export const daysBetween = (a, b) => Math.round((toUTC(b) - toUTC(a)) / DAY);

export function range(mode, anchor, end) {
  if (mode === "day") return { from: anchor, to: anchor };
  if (mode === "week") {
    const from = addDays(anchor, -dow(anchor));
    return { from, to: addDays(from, 6) };
  }
  if (mode === "weekend") {
    if (dow(anchor) === 0) return { from: addDays(anchor, -2), to: anchor };
    const fri = addDays(anchor, 5 - dow(anchor));
    return { from: fri, to: addDays(fri, 2) };
  }
  return { from: anchor, to: end || addDays(anchor, 89) };
}

// Move the current selection a week forward (dir 1) or back (dir -1).
export function shiftWeek(sel, dir) {
  const n = 7 * dir;
  if (sel.mode === "range") {
    const { from, to } = range("range", sel.anchor, sel.rangeEnd || undefined);
    return { anchor: addDays(from, n), rangeEnd: addDays(to, n) };
  }
  return { anchor: addDays(sel.anchor, n), rangeEnd: undefined };
}

const dateOf = (s) => s.slice(0, 10);
const timeOf = (s) => (s.length > 10 ? s.slice(11, 16) : "");

function passes(ev, f) {
  if (ev.ring === "far" && !f.far) return false;
  if (f.categories && f.categories.size && !f.categories.has(ev.category)) return false;
  return true;
}

export function visible(events, f) {
  const byDay = new Map();
  const ongoing = [];
  const put = (date, item) => {
    if (!byDay.has(date)) byDay.set(date, []);
    byDay.get(date).push(item);
  };
  for (const ev of events) {
    if (!passes(ev, f)) continue;
    const start = dateOf(ev.start);
    const end = ev.end ? dateOf(ev.end) : start;
    if (ev.kind === "ongoing") {
      if (start <= f.to && end >= f.from) ongoing.push({ ev, closesSoon: daysBetween(f.from, end) <= 14 });
    } else if (ev.kind === "weekly") {
      const d = (ev.dates || []).find((x) => x >= f.from && x <= f.to);
      if (d) put(d, { ev, date: d, label: `Every ${WEEKDAYS[dow(d)]}` });
    } else if (ev.kind === "multi_day") {
      for (let d = start > f.from ? start : f.from; d <= end && d <= f.to; d = addDays(d, 1)) put(d, { ev, date: d });
    } else if (start >= f.from && start <= f.to) {
      put(start, { ev, date: start });
    }
  }
  const sortKey = (i) => (i.ev.all_day || i.ev.kind === "multi_day" ? "0" : "1" + timeOf(i.ev.start)) + i.ev.title;
  const days = [...byDay.keys()].sort().map((date) => ({
    date,
    items: byDay.get(date).sort((a, b) => sortKey(a).localeCompare(sortKey(b))),
  }));
  ongoing.sort((a, b) => (a.ev.end || "").localeCompare(b.ev.end || ""));
  return { days, ongoing };
}

export function dotDays(events, month, filters) {
  const from = `${month}-01`;
  const to = addDays(addDays(from, 31).slice(0, 7) + "-01", -1);
  const { days } = visible(events, { ...filters, from, to });
  return new Set(days.map((d) => d.date));
}

const icsText = (s) => String(s || "").replace(/\\/g, "\\\\").replace(/([,;])/g, "\\$1").replace(/\n/g, "\\n");
const compact = (d) => d.replace(/-/g, "");

export function ics(ev, date) {
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NWA Events//EN", "BEGIN:VEVENT",
    `UID:${ev.id}-${date || dateOf(ev.start)}@nwa-events`, `SUMMARY:${icsText(ev.title)}`];
  const day = date || dateOf(ev.start);
  if (ev.all_day || ev.start.length <= 10) {
    const last = ev.kind === "weekly" || !ev.end ? day : dateOf(ev.end);
    lines.push(`DTSTART;VALUE=DATE:${compact(day)}`, `DTEND;VALUE=DATE:${compact(addDays(last, 1))}`);
  } else {
    const t = timeOf(ev.start);
    let endDay = day, endT;
    if (ev.end && ev.kind !== "weekly" && ev.end.length > 10) {
      endDay = dateOf(ev.end);
      endT = timeOf(ev.end);
    } else {
      const mins = +t.slice(0, 2) * 60 + +t.slice(3, 5) + 120;
      endDay = addDays(day, Math.floor(mins / 1440));
      endT = `${String(Math.floor((mins % 1440) / 60)).padStart(2, "0")}:${String(mins % 60).padStart(2, "0")}`;
    }
    lines.push(`DTSTART;TZID=America/Chicago:${compact(day)}T${t.replace(":", "")}00`,
      `DTEND;TZID=America/Chicago:${compact(endDay)}T${endT.replace(":", "")}00`);
  }
  const where = [ev.venue, ev.town].filter(Boolean).join(", ");
  if (where) lines.push(`LOCATION:${icsText(where)}`);
  const url = safeUrl(ev.url);
  if (url) lines.push(`URL:${url.replace(/[\r\n]/g, "")}`);
  lines.push("END:VEVENT", "END:VCALENDAR");
  return lines.join("\r\n") + "\r\n";
}

export function safeUrl(u) {
  if (typeof u !== "string") return null;
  const t = u.trim();
  return /^https?:\/\//i.test(t) ? t : null;
}

export const isNew = (ev, generated) => !!generated && ev.first_seen === generated.slice(0, 10);

// A home-screen app can sit in the background for days and come back showing old data.
// Reload when it returns after 30+ minutes away or on a new Chicago day.
export function shouldReload(hiddenAt, now, loadedDay) {
  if (hiddenAt == null) return false;
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(now));
  return now - hiddenAt >= 30 * 60e3 || day !== loadedDay;
}
