import test from "node:test";
import assert from "node:assert/strict";
import { range, visible, dotDays, ics, isNew } from "../logic.js";

const base = { venue: "V", town: "Rogers", ring: "nwa", miles: 0, category: "Music & Symphony", url: "u", sources: ["s"], first_seen: "2027-01-04", weekday: null, dates: [], end: null, all_day: false };
const ev = (o) => ({ ...base, id: o.title, ...o });
const F = (from, to, extra = {}) => ({ from, to, categories: new Set(), far: false, ...extra });

test("week range is Sun–Sat", () => {
  assert.deepEqual(range("week", "2027-01-13"), { from: "2027-01-10", to: "2027-01-16" });
});

test("weekend range", () => {
  assert.deepEqual(range("weekend", "2027-01-13"), { from: "2027-01-15", to: "2027-01-17" });
  assert.deepEqual(range("weekend", "2027-01-17"), { from: "2027-01-15", to: "2027-01-17" });
});

test("day and default range", () => {
  assert.deepEqual(range("day", "2027-01-13"), { from: "2027-01-13", to: "2027-01-13" });
  assert.deepEqual(range("range", "2027-01-01"), { from: "2027-01-01", to: "2027-03-31" });
  assert.deepEqual(range("range", "2027-01-01", "2027-01-05"), { from: "2027-01-01", to: "2027-01-05" });
});

test("multi_day expands", () => {
  const e = ev({ title: "Fest", start: "2027-01-15", end: "2027-01-17", all_day: true, kind: "multi_day" });
  const { days } = visible([e], F("2027-01-10", "2027-01-20"));
  assert.deepEqual(days.map((d) => d.date), ["2027-01-15", "2027-01-16", "2027-01-17"]);
});

test("weekly once per range", () => {
  const e = ev({ title: "Market", start: "2027-01-02T08:00", kind: "weekly", weekday: 5, dates: ["2027-01-02", "2027-01-09", "2027-01-16", "2027-01-23"] });
  const { days } = visible([e], F("2027-01-03", "2027-01-23"));
  assert.equal(days.length, 1);
  assert.equal(days[0].date, "2027-01-09");
  assert.equal(days[0].items[0].label, "Every Saturday");
});

test("weekly hidden in weeks it does not occur", () => {
  const e = ev({ title: "Market", start: "2027-01-02T08:00", kind: "weekly", weekday: 5, dates: ["2027-01-02", "2027-01-16"] });
  assert.equal(visible([e], F("2027-01-03", "2027-01-09")).days.length, 0);
});

test("ongoing strip and closes soon", () => {
  const a = ev({ title: "Show A", start: "2026-12-01", end: "2027-01-20", all_day: true, kind: "ongoing" });
  const b = ev({ title: "Show B", start: "2026-12-01", end: "2027-04-30", all_day: true, kind: "ongoing" });
  const c = ev({ title: "Later", start: "2027-03-01", end: "2027-05-30", all_day: true, kind: "ongoing" });
  const { days, ongoing } = visible([a, b, c], F("2027-01-10", "2027-01-16"));
  assert.equal(days.length, 0);
  assert.deepEqual(ongoing.map((o) => [o.ev.title, o.closesSoon]), [["Show A", true], ["Show B", false]]);
});

test("far hidden by default", () => {
  const e = ev({ title: "Tulsa", start: "2027-01-12T20:00", kind: "single", ring: "far" });
  assert.equal(visible([e], F("2027-01-10", "2027-01-16")).days.length, 0);
  assert.equal(visible([e], F("2027-01-10", "2027-01-16", { far: true })).days.length, 1);
});

test("categories filter", () => {
  const e = ev({ title: "Game", start: "2027-01-12T20:00", kind: "single", category: "Sports" });
  assert.equal(visible([e], F("2027-01-10", "2027-01-16", { categories: new Set(["Music & Symphony"]) })).days.length, 0);
});

test("all-day sorts first", () => {
  const t = ev({ title: "Timed", start: "2027-01-12T09:00", kind: "single" });
  const a = ev({ title: "AllDay", start: "2027-01-12", all_day: true, kind: "single" });
  const { days } = visible([t, a], F("2027-01-12", "2027-01-12"));
  assert.deepEqual(days[0].items.map((i) => i.ev.title), ["AllDay", "Timed"]);
});

test("dots respect filters", () => {
  const n = ev({ title: "N", start: "2027-01-12T20:00", kind: "single" });
  const f = ev({ title: "F", start: "2027-01-14T20:00", kind: "single", ring: "far" });
  assert.deepEqual([...dotDays([n, f], "2027-01", { categories: new Set(), far: false })], ["2027-01-12"]);
});

test("ics uses local time", () => {
  const s = ics(ev({ title: "Concert, Live", start: "2027-03-20T19:30", kind: "single" }));
  assert.match(s, /DTSTART;TZID=America\/Chicago:20270320T193000/);
  assert.match(s, /DTEND;TZID=America\/Chicago:20270320T213000/);
  assert.match(s, /SUMMARY:Concert\\, Live/);
  const a = ics(ev({ title: "Fair", start: "2027-03-20", end: "2027-03-22", all_day: true, kind: "multi_day" }));
  assert.match(a, /DTSTART;VALUE=DATE:20270320/);
  assert.match(a, /DTEND;VALUE=DATE:20270323/);
});

test("ics for a weekly occurrence uses that date", () => {
  const e = ev({ title: "Market", start: "2027-01-02T08:00", kind: "weekly", weekday: 5, dates: ["2027-01-02", "2027-01-09"] });
  assert.match(ics(e, "2027-01-09"), /DTSTART;TZID=America\/Chicago:20270109T080000/);
});

test("new tag", () => {
  assert.equal(isNew({ first_seen: "2027-01-11" }, "2027-01-11T04:12"), true);
  assert.equal(isNew({ first_seen: "2027-01-04" }, "2027-01-11T04:12"), false);
});

import { safeUrl } from "../logic.js";
test("only web links are allowed", () => {
  assert.equal(safeUrl("https://x.org/a"), "https://x.org/a");
  assert.equal(safeUrl("javascript:alert(1)"), null);
  assert.equal(safeUrl(" JavaScript:alert(1)"), null);
  assert.equal(safeUrl(null), null);
});

test("ics strips line breaks from urls", () => {
  const s = ics({ ...base, id: "x", title: "T", start: "2027-03-20T19:30", kind: "single", url: "https://x\r\nATTENDEE:evil" });
  assert.doesNotMatch(s, /\r\nATTENDEE/);
});

import { shiftWeek } from "../logic.js";
test("next and previous week move the selection by 7 days", () => {
  assert.deepEqual(shiftWeek({ mode: "week", anchor: "2027-01-13" }, 1), { anchor: "2027-01-20", rangeEnd: undefined });
  assert.deepEqual(shiftWeek({ mode: "weekend", anchor: "2027-01-13" }, -1), { anchor: "2027-01-06", rangeEnd: undefined });
  assert.deepEqual(shiftWeek({ mode: "range", anchor: "2027-01-01", rangeEnd: "2027-01-10" }, 1), { anchor: "2027-01-08", rangeEnd: "2027-01-17" });
  assert.deepEqual(shiftWeek({ mode: "range", anchor: "2027-01-01", rangeEnd: null }, 1), { anchor: "2027-01-08", rangeEnd: "2027-04-07" });
});

import { CATEGORIES } from "../logic.js";
test("page knows the clubs category", () => {
  assert.ok(CATEGORIES.includes("Clubs & Meetups"));
});

test("home-screen app reloads after a long time away or on a new day", async () => {
  const { shouldReload } = await import("../logic.js");
  const t = Date.parse("2027-01-13T15:00:00Z"); // 9 am Chicago
  assert.equal(shouldReload(t, t + 5 * 60e3, "2027-01-13"), false);
  assert.equal(shouldReload(t, t + 31 * 60e3, "2027-01-13"), true);
  assert.equal(shouldReload(Date.parse("2027-01-14T05:50:00Z"), Date.parse("2027-01-14T06:05:00Z"), "2027-01-13"), true);
  assert.equal(shouldReload(null, t, "2027-01-13"), false);
});

test("City Meetings is a filter", async () => {
  const { CATEGORIES } = await import("../logic.js");
  assert.ok(CATEGORIES.includes("City Meetings"));
});
