import { range, visible, dotDays, ics, isNew, safeUrl, shiftWeek, addDays, dow, WEEKDAYS, CATEGORIES, shouldReload } from "./logic.js";

const CATS = CATEGORIES;
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());

// Every visit starts fresh: this week, all categories, NWA only.
// Clear choices that older versions of the page saved.
try { ["cats", "far", "mode"].forEach((k) => localStorage.removeItem("nwaev." + k)); } catch { /* storage unavailable */ }

const state = {
  events: [], generated: "", stale: [],
  cats: new Set(),
  far: false,
  mode: "week",
  anchor: today, rangeEnd: null, picking: false,
  month: today.slice(0, 7), lastMonth: today.slice(0, 7),
};

function fmtDay(d) {
  const [y, m, day] = d.split("-").map(Number);
  return `${WEEKDAYS[dow(d)]}, ${MONTHS[m - 1].slice(0, 3)} ${day}`;
}
function fmtTime(s) {
  if (s.length <= 10) return "All day";
  let [h, m] = s.slice(11, 16).split(":").map(Number);
  const ap = h >= 12 ? "pm" : "am";
  h = h % 12 || 12;
  return `${h}${m ? ":" + String(m).padStart(2, "0") : ""} ${ap}`;
}
const monthAdd = (ym, n) => { const [y, m] = ym.split("-").map(Number); const t = y * 12 + m - 1 + n; return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`; };

function current() {
  return state.mode === "range" ? range("range", state.anchor, state.rangeEnd || undefined) : range(state.mode, state.anchor);
}
function filters() { return { categories: state.cats, far: state.far }; }

function renderChips() {
  const all = `<button type="button" class="chip" data-cat="" aria-pressed="${state.cats.size === 0}">All</button>`;
  $("chips").innerHTML = all + CATS.map((c) => `<button type="button" class="chip" data-cat="${esc(c)}" aria-pressed="${state.cats.has(c)}">${esc(c)}</button>`).join("");
}

function renderModes() {
  for (const b of $("modes").querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.mode === state.mode);
}

function renderCal() {
  const { from, to } = current();
  const [y, m] = state.month.split("-").map(Number);
  $("month").textContent = `${MONTHS[m - 1]} ${y}`;
  $("prev").disabled = state.month <= today.slice(0, 7);
  $("next").disabled = state.month >= state.lastMonth;
  const first = `${state.month}-01`;
  const dots = dotDays(state.events, state.month, filters());
  let html = ["S", "M", "T", "W", "T", "F", "S"].map((d) => `<span class="h">${d}</span>`).join("");
  html += "<span></span>".repeat(dow(first));
  for (let d = first; d.slice(0, 7) === state.month; d = addDays(d, 1)) {
    const cls = [d >= from && d <= to ? "in" : (dow(d) === 0 || dow(d) >= 5) ? "wk" : "", d === today ? "today" : "", d < today ? "past" : ""].filter(Boolean).join(" ");
    html += `<button type="button" class="${cls}" data-date="${d}" aria-label="${fmtDay(d)}${dots.has(d) ? ", has events" : ""}">${+d.slice(8)}${dots.has(d) ? "<i></i>" : ""}</button>`;
  }
  $("grid").innerHTML = html;
  const label = from === to ? fmtDay(from) : `${fmtDay(from)} to ${fmtDay(to)}`;
  $("span").textContent = state.mode === "range" && state.picking ? `${label}. Tap an end date.` : label;
}

function eventHtml(item) {
  const ev = item.ev;
  const where = [ev.venue, ev.town].filter(Boolean).join(" · ") + (ev.miles ? ` · ${ev.miles} mi` : "");
  const link = safeUrl(ev.url);
  const title = link ? `<a href="${esc(link)}" target="_blank" rel="noopener">${esc(ev.title)}</a>` : esc(ev.title);
  const time = ev.kind === "multi_day" ? "All day" : fmtTime(ev.start);
  return `<article class="ev"><div class="t">${esc(time)}</div><div>
    <h3>${title}</h3><p class="m">${esc(where)}</p>
    <div class="tags">${isNew(ev, state.generated) ? '<span class="tag new">New</span>' : ""}
    ${item.label ? `<span class="tag rep">${esc(item.label)}</span>` : ""}<span class="tag">${esc(ev.category)}</span>
    <button type="button" class="add" data-id="${esc(ev.id)}" data-date="${esc(item.date)}"aria-label="Add to calendar">+ Calendar</button></div></div></article>`;
}

function renderList() {
  const { from, to } = current();
  const { days, ongoing } = visible(state.events, { ...filters(), from, to });
  $("ongoing").hidden = ongoing.length === 0;
  $("ongoing-list").innerHTML = ongoing.map(({ ev, closesSoon }) => {
    const link = safeUrl(ev.url);
    const t = link ? `<a href="${esc(link)}" target="_blank" rel="noopener">${esc(ev.title)}</a>` : esc(ev.title);
    const until = ev.end ? ` · through ${fmtDay(ev.end.slice(0, 10))}` : "";
    return `<li>${t}<br><span class="muted">${esc([ev.venue, ev.town].filter(Boolean).join(" · "))}${esc(until)}</span>${closesSoon ? ' <span class="soon">Closes soon</span>' : ""}</li>`;
  }).join("");
  $("list").innerHTML = days.length
    ? days.map((d) => `<h2 class="day">${fmtDay(d.date)}</h2>` + d.items.map(eventHtml).join("")).join("")
    : `<p class="empty">Nothing listed for these dates${state.cats.size ? " in the chosen categories" : ""}. Try another week${state.far ? "" : ", or turn on Farther afield"}.</p>`;
}

function renderWeekNav() {
  const { to } = current();
  $("prev-week").disabled = addDays(to, -7) < today;
  $("next-week").disabled = addDays(current().from, 7).slice(0, 7) > state.lastMonth;
}

function render() { renderChips(); renderModes(); renderCal(); renderList(); renderWeekNav(); }

$("chips").addEventListener("click", (e) => {
  const b = e.target.closest(".chip"); if (!b) return;
  const c = b.dataset.cat;
  if (!c) state.cats.clear(); else state.cats.has(c) ? state.cats.delete(c) : state.cats.add(c);
  render();
});
$("modes").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state.mode = b.dataset.mode;
  state.picking = false;
  if (state.mode === "range") { state.anchor = state.anchor < today ? today : state.anchor; state.rangeEnd = null; }
  render();
});
$("grid").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-date]"); if (!b) return;
  const d = b.dataset.date;
  if (state.mode === "range") {
    if (!state.picking) { state.anchor = d; state.rangeEnd = d; state.picking = true; }
    else { if (d < state.anchor) { state.rangeEnd = state.anchor; state.anchor = d; } else state.rangeEnd = d; state.picking = false; }
  } else state.anchor = d;
  render();
});
for (const [id, dir] of [["prev-week", -1], ["next-week", 1]]) {
  $(id).addEventListener("click", () => {
    Object.assign(state, shiftWeek(state, dir), { picking: false });
    state.month = state.anchor.slice(0, 7);
    render();
    $("list").scrollIntoView({ block: "start" });
  });
}
$("prev").addEventListener("click", () => { state.month = monthAdd(state.month, -1); renderCal(); });
$("next").addEventListener("click", () => { state.month = monthAdd(state.month, 1); renderCal(); });
$("far").addEventListener("change", (e) => { state.far = e.target.checked; renderCal(); renderList(); });
$("list").addEventListener("click", (e) => {
  const b = e.target.closest(".add"); if (!b) return;
  const ev = state.events.find((x) => x.id === b.dataset.id); if (!ev) return;
  const blob = new Blob([ics(ev, b.dataset.date)], { type: "text/calendar" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${ev.title.replace(/[^\w ]+/g, "").trim().slice(0, 50) || "event"}.ics`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
});

async function load() {
  $("far").checked = state.far;
  try {
    const r = await fetch("data/events.json", { cache: "no-cache" });
    const data = await r.json();
    state.events = data.events || [];
    state.generated = data.generated || "";
    state.stale = data.stale || [];
  } catch {
    $("list").innerHTML = '<p class="empty">Events could not be loaded. Check your connection and reload.</p>';
    return;
  }
  const last = state.events.reduce((m, e) => { const d = (e.dates && e.dates.length ? e.dates.at(-1) : (e.end || e.start)).slice(0, 7); return d > m ? d : m; }, today.slice(0, 7));
  state.lastMonth = last;
  if (state.generated) $("updated").textContent = `Updated ${fmtDay(state.generated.slice(0, 10))}`;
  $("stale").textContent = state.stale.length ? `Some listings from ${state.stale.map((s) => s.name).join(", ")} are from an earlier week.` : "";
  render();
}
load();

let hiddenAt = null;
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") { hiddenAt = Date.now(); return; }
  if (shouldReload(hiddenAt, Date.now(), today)) location.reload();
  hiddenAt = null;
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted && shouldReload(hiddenAt ?? 0, Date.now(), today)) location.reload();
});
