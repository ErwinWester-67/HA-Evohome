// Evohome Planner – web page. Plain JavaScript, no build step.
// All URLs are relative: Home Assistant ingress serves the page under a token path.
"use strict";

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const DAY_SHORT = { monday: "ma", tuesday: "di", wednesday: "wo", thursday: "do", friday: "vr", saturday: "za", sunday: "zo" };
const DAY_LONG = { monday: "maandag", tuesday: "dinsdag", wednesday: "woensdag", thursday: "donderdag", friday: "vrijdag", saturday: "zaterdag", sunday: "zondag" };
const MODE_NL = { FollowSchedule: "volgt schema", TemporaryOverride: "tijdelijk aangepast", PermanentOverride: "permanent aangepast" };
const MAX_POINTS = 6;
const STEP = 10; // minutes

const app = {
  state: null,        // /api/state
  schedules: null,    // /api/schedules
  backups: null,      // /api/backups
  drafts: {},         // zone_id -> edited schedule
  zone: null,         // selected zone in the editor
  openDay: null,      // day with the exact editor open
  live: false,
};

// ---------- helpers ----------

const $ = (id) => document.getElementById(id);
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
const clone = (value) => JSON.parse(JSON.stringify(value));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const toMin = (time) => { const [h, m] = time.split(":").map(Number); return h * 60 + m; };
const toTime = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;
const fmtTemp = (t) => (t == null ? "?" : `${Number(t).toLocaleString("nl-NL", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} °C`);
const fmtMinutes = (m) => (m < 60 ? `${m} min` : `${m / 60} uur`);

function fmtWhen(iso) {
  if (!iso) return "";
  const today = (app.state?.now || "").slice(0, 10);
  const time = iso.slice(11, 16);
  return iso.slice(0, 10) === today ? time : `${iso.slice(8, 10)}-${iso.slice(5, 7)} ${time}`;
}

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: {} };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, init);
  let data = null;
  try { data = await response.json(); } catch { /* not JSON */ }
  if (!response.ok) throw new Error(data?.error || `Fout ${response.status}`);
  return data;
}

let toastTimer;
function toast(text, error = false) {
  const el = $("toast");
  el.textContent = text;
  el.className = error ? "error" : "";
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, error ? 7000 : 4000);
}

// Temperature colour: a smooth scale from blue (cold) to red (hot).
// 18 °C yellow, 20 °C orange, 22 °C and warmer red.
const TEMP_STOPS = [
  [12, [37, 99, 235]],   // blue: cold
  [16, [96, 165, 250]],  // light blue
  [18, [250, 204, 21]],  // yellow
  [20, [249, 115, 22]],  // orange
  [22, [220, 38, 38]],   // red: warm
  [25, [185, 28, 28]],   // deeper red: hot
];
function tempRgb(t) {
  if (t <= TEMP_STOPS[0][0]) return TEMP_STOPS[0][1];
  for (let i = 1; i < TEMP_STOPS.length; i++) {
    const [t1, c1] = TEMP_STOPS[i];
    if (t <= t1) {
      const [t0, c0] = TEMP_STOPS[i - 1];
      const x = (t - t0) / (t1 - t0);
      return c0.map((v, k) => Math.round(v + (c1[k] - v) * x));
    }
  }
  return TEMP_STOPS[TEMP_STOPS.length - 1][1];
}
function tempColor(t) { return `rgb(${tempRgb(t).join(" ")})`; }
// Dark text on light colours (yellow, light blue), white text on dark ones.
function tempText(t) {
  const [r, g, b] = tempRgb(t);
  return 0.299 * r + 0.587 * g + 0.114 * b > 150 ? "#1f2a3c" : "#fff";
}
function legendHtml() {
  const from = 10, to = 26;
  const stops = TEMP_STOPS.map(([t]) => `${tempColor(t)} ${((t - from) / (to - from)) * 100}%`).join(", ");
  const labels = [12, 15, 18, 20, 22, 25]
    .map((t) => `<span style="left:${((t - from) / (to - from)) * 100}%">${t}°</span>`).join("");
  return `<div class="legend"><div class="legend-bar" style="background:linear-gradient(to right, ${tempColor(from)} 0%, ${stops}, ${tempColor(to)} 100%)"></div>
    <div class="legend-labels">${labels}</div></div>`;
}

// ---------- loading ----------

async function loadState() {
  app.state = await api("api/state");
  renderHeader(); renderBanners(); renderOverview(); renderSettings();
  // Zone names in the editor come from Home Assistant; only redraw when they change,
  // so a push does not disturb dragging or typing.
  const names = app.state.zones.map((z) => z.zone_id + z.name).join("|");
  if (app.schedules && names !== app.names) { app.names = names; renderEditor(); }
}
async function loadSchedules() {
  app.schedules = await api("api/schedules");
  if (!app.zone || !zoneData(app.zone)) app.zone = app.schedules.zones[0]?.zone_id || null;
  renderEditor();
}
async function loadBackups() {
  app.backups = await api("api/backups");
  renderBackups();
}
async function loadAll() {
  const results = await Promise.allSettled([loadState(), loadSchedules(), loadBackups()]);
  const failed = results.find((r) => r.status === "rejected");
  if (failed) toast(`Laden mislukt: ${failed.reason.message}`, true);
}

// ---------- push (WebSocket) with fallback ----------

let retry = 1000;
function connectPush() {
  const url = new URL("ws", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  let ws;
  try { ws = new WebSocket(url); } catch { return schedulePush(); }
  ws.onopen = () => { retry = 1000; setLive(true); loadAll(); };
  ws.onmessage = (event) => {
    let msg; try { msg = JSON.parse(event.data); } catch { return; }
    if (msg.type !== "changed") return;
    const topics = msg.topics || [];
    if (topics.includes("state")) loadState().catch(() => {});
    if (topics.includes("schedules")) loadSchedules().catch(() => {});
    if (topics.includes("backups")) loadBackups().catch(() => {});
  };
  ws.onclose = () => { setLive(false); schedulePush(); };
}
function schedulePush() {
  setTimeout(connectPush, retry);
  retry = Math.min(retry * 2, 30000);
}
function setLive(on) {
  app.live = on;
  const el = $("live");
  el.className = `live ${on ? "on" : "off"}`;
  el.textContent = on ? "● live" : "● offline";
  el.title = on ? "Wijzigingen verschijnen vanzelf" : "Geen live-verbinding; gebruik Verversen (of wacht: elke minuut)";
}
// Fallback: without a live connection, reload the state every minute.
setInterval(() => { if (!app.live && !document.hidden) loadState().catch(() => {}); }, 60000);

// ---------- tabs ----------

function showTab() {
  const tab = (location.hash || "#overzicht").slice(1);
  document.querySelectorAll(".tab").forEach((s) => { s.hidden = s.id !== `tab-${tab}`; });
  document.querySelectorAll("#tabs a").forEach((a) => a.classList.toggle("active", a.dataset.tab === tab));
}
window.addEventListener("hashchange", showTab);

// ---------- header, banners ----------

function renderHeader() {
  $("version").textContent = app.state.version;
}

function renderBanners() {
  const s = app.state;
  const parts = [];
  if (s.settings.dry_run) {
    parts.push(`<div class="banner"><b>Proefstand staat aan.</b> De bewaker kijkt mee en meldt wat hij zou doen, maar wijzigt niets.
      <button class="small" data-action="dry-off">Proefstand uitzetten</button></div>`);
  }
  if (!s.ha.connected) parts.push(`<div class="banner bad">Geen verbinding met Home Assistant: ${esc(s.ha.error || "bezig…")}</div>`);
  $("banners").innerHTML = parts.join("");
}

// ---------- overview ----------

function renderOverview() {
  const zones = app.state.zones;
  $("zones").innerHTML = zones.length
    ? `<div class="zone-grid">${zones.map((z) => {
        let mode = MODE_NL[z.mode] || z.mode || "?";
        if (z.mode && z.mode !== "FollowSchedule") mode += z.until ? ` tot ${fmtWhen(z.until)}` : " (geen eindtijd)";
        return `<div class="zone-card">
          <div class="name">${esc(z.name)}</div>
          <div class="temp">${z.current == null ? "–" : fmtTemp(z.current)}</div>
          <div>doel ${fmtTemp(z.target)}</div>
          <div class="small">${esc(mode)}</div>
          ${z.note.text ? `<div class="small ${esc(z.note.kind)}">${esc(z.note.text)}</div>` : ""}
        </div>`;
      }).join("")}</div>`
    : `<p class="muted">Nog geen evohome-zones ontvangen van Home Assistant.</p>`;

  const items = app.state.activity;
  $("activity").innerHTML = items.length
    ? `<table>${items.map((a) => `<tr><td class="muted small">${esc(fmtWhen(a.time))}</td><td>${esc(a.zone)}</td>
        <td class="${a.level === "warning" ? "warn" : ""}">${esc(a.text)}</td></tr>`).join("")}</table>`
    : `<p class="muted">Nog niets gebeurd sinds de start.</p>`;
}

// ---------- settings ----------

function choiceLabel(c) {
  if (c === "default") return `standaard (${fmtMinutes(app.state.settings.default_minutes)})`;
  if (c === "off") return "uit (niet bewaken)";
  return fmtMinutes(c);
}

function renderSettings() {
  const s = app.state.settings;
  $("dry-run").innerHTML = s.dry_run
    ? `<p><b>Proefstand: aan.</b> Er wordt niets gewijzigd. <button class="small" data-action="dry-off">Uitzetten</button></p>`
    : `<p><b>Proefstand: uit.</b> De bewaker zet zelf overrides. <button class="small secondary" data-action="dry-on">Proefstand aanzetten</button></p>`;
  $("default-minutes").innerHTML = s.default_choices
    .map((m) => `<option value="${m}" ${m === s.default_minutes ? "selected" : ""}>${fmtMinutes(m)}</option>`).join("");
  $("default-source").textContent = s.default_from_option ? "(uit de app-opties)" : "(hier ingesteld)";
  $("zone-settings").innerHTML = app.state.zones.length
    ? `<table>${app.state.zones.map((z) => `<tr><td>${esc(z.name)}</td><td>
        <select data-zone-choice="${esc(z.zone_id)}">${s.zone_choices.map((c) =>
          `<option value="${c}" ${String(c) === String(z.choice) ? "selected" : ""}>${esc(choiceLabel(c))}</option>`).join("")}
        </select></td></tr>`).join("")}</table>`
    : `<p class="muted">Nog geen zones.</p>`;

  const ha = app.state.ha, evo = app.state.evohome;
  $("connections").innerHTML = `
    <p>Home Assistant: ${ha.connected ? `<span class="ok">verbonden</span> (versie ${esc(ha.version)})` : `<span class="bad">niet verbonden</span> ${esc(ha.error || "")}`}</p>
    <p>Honeywell (schema's): ${!evo.configured ? `<span class="warn">geen account</span> – alleen het terugvallen werkt. Voor schema's: vul e-mailadres en wachtwoord in bij <b>Configuration</b> van de app (die velden zijn verborgen: zet eerst
      <b>Show unused optional configuration options</b> aan), klik Save en herstart de app.`
      : evo.error ? `<span class="bad">${esc(evo.error)}</span>` : `<span class="ok">in orde</span>`}</p>`;
}

async function saveSetting(body) {
  try { await api("api/settings", { method: "POST", body }); await loadState(); toast("Opgeslagen"); }
  catch (err) { toast(err.message, true); }
}

document.addEventListener("click", (event) => {
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (action === "dry-off") saveSetting({ dry_run: false });
  if (action === "dry-on") saveSetting({ dry_run: true });
});
$("default-minutes").addEventListener("change", (e) => saveSetting({ default_minutes: Number(e.target.value) }));
$("zone-settings").addEventListener("change", (e) => {
  const zone = e.target.dataset.zoneChoice;
  if (!zone) return;
  const value = e.target.value;
  saveSetting({ zone_id: zone, choice: /^\d+$/.test(value) ? Number(value) : value });
});

// ---------- schedule editor ----------

function zoneData(id) { return app.schedules?.zones.find((z) => z.zone_id === id); }
function haName(id, fallback) { return app.state?.zones.find((z) => z.zone_id === id)?.name || fallback; }
function current(id) { return app.drafts[id] || zoneData(id)?.schedule; }
function isChanged(id) { return !!app.drafts[id] && !same(app.drafts[id], zoneData(id)?.schedule); }

function editDraft(id, change) {
  const draft = clone(current(id));
  change(draft);
  for (const day of DAYS) draft[day].sort((a, b) => toMin(a.time) - toMin(b.time));
  if (same(draft, zoneData(id).schedule)) delete app.drafts[id];
  else app.drafts[id] = draft;
  renderEditor();
}

function renderEditor() {
  if (drag) return; // redraw after the drag
  const data = app.schedules;
  const msg = $("schedule-message");
  if (!data) return;
  if (!data.configured) {
    msg.innerHTML = `<div class="banner">Om schema's te lezen en te wijzigen heeft de app je Honeywell-account nodig.
Vul e-mailadres en wachtwoord in bij <b>Configuration</b> van de app (die velden zijn verborgen: zet eerst
      <b>Show unused optional configuration options</b> aan), klik Save en herstart de app.</div>`;
  } else if (data.error) {
    msg.innerHTML = `<div class="banner">${esc(data.error)}</div>`;
  } else msg.innerHTML = "";

  $("zone-picker").innerHTML = data.zones.map((z) =>
    `<button class="chip ${z.zone_id === app.zone ? "active" : ""}" data-zone="${esc(z.zone_id)}">
      ${esc(haName(z.zone_id, z.name))}${isChanged(z.zone_id) ? ' <span class="dot">•</span>' : ""}</button>`).join("");

  const zone = zoneData(app.zone);
  $("fetched").textContent = zone?.fetched_at ? `opgehaald ${fmtWhen(zone.fetched_at)}` : "";
  if (!zone || !zone.schedule) {
    $("week").innerHTML = data.configured ? `<p class="muted">Schema's worden opgehaald…</p>` : "";
    renderChangesBar();
    return;
  }
  const schedule = current(app.zone);
  const ticks = [0, 3, 6, 9, 12, 15, 18, 21, 24]
    .map((h) => `<span style="left:${(h / 24) * 100}%">${h}</span>`).join("");
  let html = zone.dhw ? "" : legendHtml();
  html += `<div class="ticks"><div></div><div>${ticks}</div></div>`;
  DAYS.forEach((day, i) => {
    const changed = !same(schedule[day], zone.schedule[day]);
    html += `<div class="day">
      <div class="day-head">
        <div class="day-label ${changed ? "changed" : ""}" data-day="${day}" title="${DAY_LONG[day]} – tik om exact te bewerken">${DAY_SHORT[day]}</div>
        <div class="bar" data-bar="${day}">${barHtml(schedule, i, zone.dhw)}</div>
      </div>
      ${app.openDay === day ? dayEditorHtml(day, schedule[day], zone) : ""}
    </div>`;
  });
  $("week").innerHTML = html;
  renderChangesBar();
}

// Segments of one day; before the first switchpoint the previous day's last value applies.
function barHtml(schedule, index, dhw) {
  const points = schedule[DAYS[index]];
  const prevDay = schedule[DAYS[(index + 6) % 7]];
  const value = (p) => (dhw ? p.state : p.temperature);
  let start = 0;
  let val = prevDay.length ? value(prevDay[prevDay.length - 1]) : (points.length ? value(points[points.length - 1]) : null);
  const segs = [];
  for (const p of points) {
    const at = toMin(p.time);
    if (at > start) segs.push([start, at, val]);
    start = at; val = value(p);
  }
  segs.push([start, 1440, val]);
  let html = segs.map(([a, b, v]) => {
    const width = ((b - a) / 1440) * 100;
    const color = dhw ? (v === "on" ? "#d9480f" : "#868e96") : tempColor(v);
    const ink = dhw ? "#fff" : tempText(v);
    const label = width > 7 ? (dhw ? (v === "on" ? "aan" : "uit") : `${Number(v).toLocaleString("nl-NL")}°`) : "";
    return `<div class="seg" style="left:${(a / 1440) * 100}%;width:${width}%;background:${color};color:${ink}">${label}</div>`;
  }).join("");
  html += points.map((p, i) =>
    `<div class="handle" data-point="${i}" style="left:${(toMin(p.time) / 1440) * 100}%" title="${p.time}"></div>`).join("");
  return html;
}

function dayEditorHtml(day, points, zone) {
  const rows = points.map((p, i) => `<div class="point">
      <input type="time" step="600" value="${p.time}" data-edit-time="${i}">
      ${zone.dhw
        ? `<select data-edit-state="${i}"><option value="on" ${p.state === "on" ? "selected" : ""}>aan</option><option value="off" ${p.state === "off" ? "selected" : ""}>uit</option></select>`
        : `<input type="number" step="0.5" min="${zone.min}" max="${zone.max}" value="${p.temperature}" data-edit-temp="${i}"> °C`}
      <button class="small secondary" data-remove="${i}" ${points.length <= 1 ? "disabled" : ""} title="Verwijderen">✕</button>
    </div>`).join("");
  const others = DAYS.filter((d) => d !== day)
    .map((d) => `<label><input type="checkbox" value="${d}" data-copy-day> ${DAY_SHORT[d]}</label>`).join("");
  return `<div class="day-editor" data-editor="${day}">
    <b>${DAY_LONG[day]}</b>
    ${rows}
    <div class="row wrap">
      <button class="small secondary" data-add ${points.length >= MAX_POINTS ? "disabled" : ""}>+ schakelmoment</button>
      <button class="small secondary" data-close>Sluiten</button>
    </div>
    <div class="checks"><span class="muted small">Kopiëren naar:</span>${others}
      <button class="small secondary" data-copy-week="werk">ma–vr</button>
      <button class="small secondary" data-copy-week="all">alle</button>
      <button class="small" data-copy-go>Kopieer</button></div>
  </div>`;
}

$("zone-picker").addEventListener("click", (e) => {
  const id = e.target.closest("[data-zone]")?.dataset.zone;
  if (id) { app.zone = id; app.openDay = null; renderEditor(); }
});

$("week").addEventListener("click", (e) => {
  if (e.target.closest(".handle")) return; // handled by the pointer events
  const bar = e.target.closest("[data-bar]");
  if (bar) { app.openDay = bar.dataset.bar; renderEditor(); return; }
  const label = e.target.closest("[data-day]");
  if (label) { app.openDay = app.openDay === label.dataset.day ? null : label.dataset.day; renderEditor(); return; }
  const editor = e.target.closest("[data-editor]");
  if (!editor) return;
  const day = editor.dataset.editor;
  const zone = zoneData(app.zone);
  if (e.target.closest("[data-close]")) { app.openDay = null; renderEditor(); }
  else if (e.target.closest("[data-remove]")) {
    const i = Number(e.target.closest("[data-remove]").dataset.remove);
    editDraft(app.zone, (d) => d[day].splice(i, 1));
  } else if (e.target.closest("[data-add]")) {
    editDraft(app.zone, (d) => {
      const pts = d[day];
      const used = new Set(pts.map((p) => toMin(p.time)));
      let at = pts.length ? Math.min(toMin(pts[pts.length - 1].time) + 60, 1430) : 720;
      while (used.has(at) && at > 0) at -= STEP;
      const last = pts[pts.length - 1];
      pts.push(zone.dhw ? { time: toTime(at), state: last?.state === "on" ? "off" : "on" }
                        : { time: toTime(at), temperature: last ? last.temperature : 20 });
    });
  } else if (e.target.closest("[data-copy-week]")) {
    const which = e.target.closest("[data-copy-week]").dataset.copyWeek;
    editor.querySelectorAll("[data-copy-day]").forEach((box) => {
      box.checked = which === "all" || DAYS.indexOf(box.value) < 5;
    });
  } else if (e.target.closest("[data-copy-go]")) {
    const targets = [...editor.querySelectorAll("[data-copy-day]:checked")].map((b) => b.value);
    if (!targets.length) return toast("Kies eerst een of meer dagen.");
    editDraft(app.zone, (d) => { for (const t of targets) d[t] = clone(d[day]); });
    toast(`${DAY_LONG[day]} gekopieerd naar ${targets.map((t) => DAY_SHORT[t]).join(", ")}`);
  }
});

$("week").addEventListener("change", (e) => {
  const editor = e.target.closest("[data-editor]");
  if (!editor) return;
  const day = editor.dataset.editor;
  const zone = zoneData(app.zone);
  if (e.target.dataset.editTime !== undefined) {
    const i = Number(e.target.dataset.editTime);
    let min = toMin(e.target.value || "00:00");
    min = Math.round(min / STEP) * STEP;
    if (min >= 1440) min = 1430;
    const taken = current(app.zone)[day].some((p, j) => j !== i && toMin(p.time) === min);
    if (taken) { toast("Op die tijd staat al een schakelmoment.", true); return renderEditor(); }
    editDraft(app.zone, (d) => { d[day][i].time = toTime(min); });
  } else if (e.target.dataset.editTemp !== undefined) {
    const i = Number(e.target.dataset.editTemp);
    let t = Math.round(Number(e.target.value) * 2) / 2;
    t = Math.max(zone.min, Math.min(zone.max, t));
    editDraft(app.zone, (d) => { d[day][i].temperature = t; });
  } else if (e.target.dataset.editState !== undefined) {
    const i = Number(e.target.dataset.editState);
    editDraft(app.zone, (d) => { d[day][i].state = e.target.value; });
  }
});

// Dragging a switchpoint along the bar (mouse and touch).
let drag = null;
$("week").addEventListener("pointerdown", (e) => {
  const handle = e.target.closest(".handle");
  if (!handle) return;
  e.preventDefault();
  const bar = handle.closest("[data-bar]");
  const day = bar.dataset.bar;
  const i = Number(handle.dataset.point);
  const points = current(app.zone)[day];
  drag = {
    day, i, bar, handle, moved: false,
    min: i > 0 ? toMin(points[i - 1].time) + STEP : 0,
    max: i < points.length - 1 ? toMin(points[i + 1].time) - STEP : 1440 - STEP,
    value: toMin(points[i].time),
    tip: document.createElement("div"),
  };
  drag.tip.className = "handle-tip";
  bar.appendChild(drag.tip);
  handle.classList.add("dragging");
  handle.setPointerCapture(e.pointerId);
  moveDrag(e);
});
$("week").addEventListener("pointermove", (e) => { if (drag) moveDrag(e); });
function moveDrag(e) {
  const rect = drag.bar.getBoundingClientRect();
  let min = Math.round((((e.clientX - rect.left) / rect.width) * 1440) / STEP) * STEP;
  min = Math.max(drag.min, Math.min(drag.max, min));
  if (min !== drag.value) drag.moved = true;
  drag.value = min;
  const left = `${(min / 1440) * 100}%`;
  drag.handle.style.left = left;
  drag.tip.style.left = left;
  drag.tip.textContent = toTime(min);
}
function endDrag() {
  if (!drag) return;
  const { day, i, value, moved } = drag;
  drag = null;
  document.querySelectorAll(".handle-tip").forEach((el) => el.remove());
  if (moved) editDraft(app.zone, (d) => { d[day][i].time = toTime(value); });
  else { app.openDay = day; renderEditor(); }
}
$("week").addEventListener("pointerup", endDrag);
$("week").addEventListener("pointercancel", endDrag);

$("reset-zone").addEventListener("click", () => {
  if (!app.drafts[app.zone]) return toast("Deze zone heeft geen wijzigingen.");
  delete app.drafts[app.zone];
  renderEditor();
});

$("copy-zone").addEventListener("click", () => {
  const zone = zoneData(app.zone);
  if (!zone?.schedule) return;
  const others = app.schedules.zones.filter((z) => z.zone_id !== app.zone && z.dhw === zone.dhw && z.schedule);
  openDialog(`${haName(zone.zone_id, zone.name)} kopiëren naar…`,
    `<p>Het hele weekschema (met je wijzigingen) wordt overgenomen. Er wordt nog niets geschreven.</p>
     <div class="checks">${others.map((z) => `<label><input type="checkbox" value="${esc(z.zone_id)}" data-copy-zone> ${esc(haName(z.zone_id, z.name))}</label>`).join("")}</div>`,
    [{ text: "Annuleren", secondary: true }, {
      text: "Kopiëren", action: () => {
        const targets = [...document.querySelectorAll("[data-copy-zone]:checked")].map((b) => b.value);
        const source = clone(current(app.zone));
        for (const t of targets) {
          if (same(source, zoneData(t).schedule)) delete app.drafts[t];
          else app.drafts[t] = clone(source);
        }
        renderEditor();
        if (targets.length) toast(`Gekopieerd naar ${targets.length} zone(s). Controleer met Voorvertoning.`);
      },
    }]);
});

$("reload-schedules").addEventListener("click", async () => {
  if (Object.keys(app.drafts).length && !confirm("Opnieuw ophalen? Je niet-toegepaste wijzigingen blijven staan, maar worden vergeleken met het nieuwe schema.")) return;
  try { await api("api/schedules/refresh", { method: "POST" }); await loadSchedules(); toast("Schema's opgehaald"); }
  catch (err) { toast(err.message, true); }
});

// ---------- changes bar, proposals ----------

function changedZones() { return Object.keys(app.drafts).filter(isChanged); }

function renderChangesBar() {
  const zones = changedZones();
  $("changes-bar").hidden = zones.length === 0;
  $("changes-text").textContent = zones.length
    ? `Niet toegepast: ${zones.map((id) => haName(id, zoneData(id)?.name)).join(", ")}` : "";
}

$("discard-all").addEventListener("click", () => {
  if (!confirm("Alle niet-toegepaste wijzigingen weggooien?")) return;
  app.drafts = {}; renderEditor();
});

$("preview").addEventListener("click", async () => {
  const changes = changedZones().map((id) => ({ zone_id: id, schedule: app.drafts[id] }));
  if (!changes.length) return;
  try {
    const proposal = await api("api/proposals", { method: "POST", body: { changes } });
    showProposal(proposal, "Voorvertoning", () => { app.drafts = {}; });
  } catch (err) { toast(err.message, true); }
});

function describe(points) {
  if (!points.length) return "(geen)";
  return points.map((p) => `${p.time} ${p.temperature != null ? Number(p.temperature).toLocaleString("nl-NL", { minimumFractionDigits: 1 }) + "°" : p.state}`).join(" · ");
}

function showProposal(proposal, title, onApplied) {
  if (!proposal.changes.length) {
    toast("Geen verschillen met het huidige schema; er is niets te doen.");
    onApplied?.(); renderEditor();
    return;
  }
  const body = proposal.changes.map((c) => `<div class="diff-zone"><h3>${esc(c.name)}</h3>${
    Object.entries(c.days).map(([day, d]) => `<div class="diff-day"><div>${DAY_LONG[day]}</div>
      <div><div class="before">${esc(describe(d.before))}</div><div>${esc(describe(d.after))}</div></div></div>`).join("")
  }</div>`).join("");
  openDialog(title,
    `${body}<p class="muted small">Bij Toepassen maakt de app eerst een back-up van alle zones. Schrijven duurt per zone enkele seconden.</p>`,
    [{ text: "Annuleren", secondary: true, action: () => api(`api/proposals/${proposal.id}`, { method: "DELETE" }).catch(() => {}) },
     { text: "Toepassen", keepOpen: true, action: (buttons) => applyProposal(proposal, buttons, onApplied) }]);
}

async function applyProposal(proposal, buttons, onApplied) {
  buttons.forEach((b) => { b.disabled = true; });
  buttons[buttons.length - 1].innerHTML = `<span class="spinner"></span>Bezig met schrijven…`;
  try {
    const result = await api(`api/proposals/${proposal.id}/apply`, { method: "POST" });
    $("dialog").close();
    onApplied?.();
    if (result.problems.length) {
      openDialog("Niet alles is gelukt", `<ul>${result.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
        <p class="muted small">Back-up van vóór de wijziging: ${esc(result.backup)}</p>`, [{ text: "Sluiten" }]);
    } else toast(`Toegepast en gecontroleerd. Back-up: ${result.backup || "-"}`);
    await Promise.allSettled([loadSchedules(), loadBackups()]);
  } catch (err) {
    $("dialog").close();
    toast(err.message, true);
  }
}

// ---------- backups ----------

function renderBackups() {
  const items = app.backups?.backups || [];
  $("backup-list").innerHTML = items.length
    ? `<table>${items.map((b) => `<tr><td>${esc(b.created.slice(8, 10))}-${esc(b.created.slice(5, 7))}-${esc(b.created.slice(0, 4))}
        ${esc(b.created.slice(11, 16))}<br><span class="muted small">${esc(b.zones.join(", "))}</span></td>
        <td class="row end"><button class="small secondary" data-view="${esc(b.name)}">Bekijken</button>
        <button class="small" data-restore="${esc(b.name)}">Terugzetten…</button></td></tr>`).join("")}</table>`
    : `<p class="muted">Nog geen back-ups. De eerste wordt gemaakt bij de eerste wijziging.</p>`;
}

$("backup-list").addEventListener("click", async (e) => {
  const view = e.target.closest("[data-view]")?.dataset.view;
  const restore = e.target.closest("[data-restore]")?.dataset.restore;
  try {
    if (view) {
      const data = await api(`api/backups/${encodeURIComponent(view)}`);
      openDialog(`Back-up ${data.created.slice(0, 16).replace("T", " ")}`, data.zones.map((z) => `<div class="diff-zone"><h3>${esc(z.name)}</h3>${
        DAYS.map((d) => `<div class="diff-day"><div>${DAY_LONG[d]}</div><div>${esc(describe(z.schedule[d]))}</div></div>`).join("")}</div>`).join(""),
        [{ text: "Sluiten" }]);
    } else if (restore) {
      const proposal = await api(`api/backups/${encodeURIComponent(restore)}/restore`, { method: "POST" });
      showProposal(proposal, "Back-up terugzetten");
    }
  } catch (err) { toast(err.message, true); }
});

// ---------- dialog ----------

function openDialog(title, bodyHtml, buttons) {
  $("dialog-title").textContent = title;
  $("dialog-body").innerHTML = bodyHtml;
  const box = $("dialog-buttons");
  box.innerHTML = "";
  const elements = buttons.map((b) => {
    const el = document.createElement("button");
    el.type = "button";
    el.textContent = b.text;
    if (b.secondary) el.className = "secondary";
    box.appendChild(el);
    return el;
  });
  buttons.forEach((b, i) => {
    elements[i].addEventListener("click", () => {
      if (!b.keepOpen) $("dialog").close();
      b.action?.(elements);
    });
  });
  $("dialog").showModal();
}

// ---------- theme of Home Assistant ----------
// Through ingress the page runs in a frame of Home Assistant, on the same origin,
// so it may read whether HA is dark and the colours of the HA theme. Outside HA
// (or if anything fails) the browser setting is used, via style.css.

// Our colour -> HA theme variable(s), first one that is set wins.
const THEME_MAP = {
  "--bg": ["--primary-background-color"],
  "--card": ["--card-background-color", "--ha-card-background"],
  "--text": ["--primary-text-color"],
  "--muted": ["--secondary-text-color"],
  "--line": ["--divider-color"],
  "--accent": ["--primary-color"],
  "--accent-text": ["--text-primary-color"],
  "--ok": ["--success-color"],
  "--warn": ["--warning-color"],
  "--bad": ["--error-color"],
  "--chip": ["--secondary-background-color"],
  "--bar": ["--secondary-background-color"],
  "--input": ["--card-background-color", "--ha-card-background"],
  "--input-line": ["--divider-color"],
};

function readHaTheme() {
  try {
    if (window.parent === window) return null;
    const doc = window.parent.document;
    const root = doc.querySelector("home-assistant");
    const dark = root?.hass?.themes?.darkMode;
    if (typeof dark !== "boolean") return null;
    const style = window.parent.getComputedStyle(doc.documentElement);
    const colours = {};
    for (const [ours, theirs] of Object.entries(THEME_MAP)) {
      for (const name of theirs) {
        const value = style.getPropertyValue(name).trim();
        if (value) { colours[ours] = value; break; }
      }
    }
    // Some themes are dark without HA's dark mode: also look at the background.
    const bg = luminance(colours["--bg"]);
    return { dark: bg == null ? dark : bg < 0.4, colours };
  } catch {
    return null; // not inside Home Assistant, or not allowed
  }
}

// Relative luminance 0 (black) .. 1 (white) of any CSS colour, or null.
function luminance(colour) {
  if (!colour) return null;
  const probe = document.createElement("span");
  probe.style.color = colour;
  document.body.appendChild(probe);
  const rgb = getComputedStyle(probe).color.match(/[\d.]+/g);
  probe.remove();
  if (!rgb || rgb.length < 3) return null;
  const [r, g, b] = rgb.slice(0, 3).map((v) => {
    const x = Number(v) / 255;
    return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

let themeKey = "";
function syncTheme() {
  const theme = readHaTheme();
  const key = JSON.stringify(theme);
  if (key === themeKey) return;
  themeKey = key;
  const root = document.documentElement;
  for (const name of Object.keys(THEME_MAP)) root.style.removeProperty(name);
  if (!theme) { root.removeAttribute("data-theme"); return; }
  root.setAttribute("data-theme", theme.dark ? "dark" : "light");
  for (const [name, value] of Object.entries(theme.colours)) root.style.setProperty(name, value);
}
syncTheme();
setInterval(syncTheme, 2000); // follow a change of theme in Home Assistant

// ---------- start ----------

$("refresh").addEventListener("click", () => loadAll().then(() => toast("Bijgewerkt")));
window.addEventListener("beforeunload", (e) => { if (changedZones().length) { e.preventDefault(); e.returnValue = ""; } });
showTab();
loadAll();
connectPush();
