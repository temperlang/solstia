// @ts-check
// Solstia's site: the language tabs, the map and converter, the calendar,
// and the reader. Everything else is built into the page by build.py, so
// it shows before, and without, any script.

import { ZoneMap } from "./map.js";
import { monthLines, monthOf, sol } from "./sol.js";

const DEFAULT_LANGUAGE = "py";

// Each row of tabs. Choosing a language in one chooses it in all.
const groups = /** @type {HTMLElement[]} */ ([...document.querySelectorAll('[role="tablist"].tabs')]).map(
  (list) => /** @type {HTMLButtonElement[]} */ ([...list.querySelectorAll('[role="tab"]')]),
);

/**
 * Shows one language's code in every row of tabs.
 *
 * @param {string} lang
 * @param {HTMLButtonElement} [focus] the tab to focus
 */
function choose(lang, focus) {
  for (const tabs of groups) {
    if (!tabs.some((tab) => tab.dataset.lang === lang)) continue;
    for (const tab of tabs) {
      const on = tab.dataset.lang === lang;
      tab.setAttribute("aria-selected", String(on));
      tab.tabIndex = on ? 0 : -1;
      for (const id of (tab.getAttribute("aria-controls") ?? "").split(" ")) {
        const panel = document.getElementById(id);
        if (panel) panel.hidden = !on;
      }
    }
  }
  focus?.focus();
}

for (const tabs of groups) {
  for (const [i, tab] of tabs.entries()) {
    tab.addEventListener("click", () => choose(tab.dataset.lang ?? DEFAULT_LANGUAGE));
    // Arrow keys move along the tabs, and Home and End go to either end, as
    // ARIA's tabs pattern has it.
    tab.addEventListener("keydown", (event) => {
      const last = tabs.length - 1;
      const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: last }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const to = tabs[(next + tabs.length) % tabs.length];
      choose(to.dataset.lang ?? DEFAULT_LANGUAGE, to);
    });
  }
}

/** @param {string} id */
const $ = (id) => /** @type {HTMLElement} */ (document.getElementById(id));
/** @param {string} id */
const input = (id) => /** @type {HTMLInputElement} */ ($(id));

// Names the import map resolves, kept in a variable so TypeScript doesn't
// look for them.
const LIBRARY = "solstia";
/** @type {Record<string, any>} */
const s = await import(LIBRARY);

/**
 * A word as a shell would need it, quoted if it has anything but
 * Python's shlex.quote's safe characters, as the tour's command lines do.
 *
 * @param {string} word
 */
function quote(word) {
  return word !== "" && /^[\w@%+=:,./-]+$/.test(word) ? word : `'${word.replaceAll("'", "'\"'\"'")}'`;
}

/**
 * A terminal, as build.py writes one: the command line, what it printed,
 * standard error, and the exit status.
 *
 * @param {string[]} args
 * @param {{ stdout: string, stderr: string, status: number }} run
 */
function term(args, run) {
  const pre = document.createElement("pre");
  pre.className = "term";
  pre.tabIndex = 0;
  const line = ["sol", ...args].map(quote).join(" ");
  pre.setAttribute("aria-label", `What ${line} prints`);
  const cmd = pre.appendChild(document.createElement("span"));
  cmd.className = "cmd";
  const prompt = cmd.appendChild(document.createElement("span"));
  prompt.className = "prompt";
  prompt.setAttribute("aria-hidden", "true");
  prompt.textContent = "$ ";
  cmd.append(line);
  pre.append("\n", run.stdout);
  if (run.stderr) {
    const err = pre.appendChild(document.createElement("span"));
    err.className = "stderr";
    err.textContent = run.stderr;
  }
  const status = pre.appendChild(document.createElement("span"));
  status.className = `status status-${run.status === 0 ? "ok" : "err"}`;
  status.textContent = `exit status ${run.status}`;
  return pre;
}

/**
 * Runs `sol` and shows what it printed in `output`, saying in `status`
 * whether it worked.
 *
 * @param {string[]} args
 * @param {HTMLElement} output
 * @param {HTMLElement | null} [status]
 */
function show(args, output, status) {
  const run = sol(s, args);
  output.replaceChildren(term(args, run));
  if (status) {
    status.textContent = run.status === 0 ? "" : run.stderr.split("\n")[0].replace(/^sol: /, "");
    status.classList.toggle("bad", run.status !== 0);
  }
  return run;
}

/**
 * Wires example buttons: each fills the inputs from its arguments.
 *
 * @param {HTMLElement} list
 * @param {(args: string[]) => void} use
 */
function chips(list, use) {
  for (const button of list.querySelectorAll("button.chip")) {
    button.addEventListener("click", () => use(JSON.parse(/** @type {HTMLElement} */ (button).dataset.args ?? "[]")));
  }
}

const zoneIds = /** @type {string[]} */ (s.TimeZone.availableIds());
$("zone-ids").replaceChildren(...zoneIds.map((id) => Object.assign(document.createElement("option"), { value: id })));

// The converter: an instant in the zones listed.

const atTime = input("at-time");
const atZones = /** @type {HTMLTextAreaElement} */ ($("at-zones"));
const atOutput = $("at-output");
const atStatus = $("at-status");

function zonesListed() {
  return atZones.value.split("\n").map((id) => id.trim()).filter(Boolean);
}

function convert() {
  show(["at", atTime.value.trim(), ...zonesListed()], atOutput, atStatus);
  if (zoneMap) {
    zoneMap.marked = new Set(zonesListed());
    zoneMap.draw();
    describePick();
  }
}

atTime.addEventListener("input", convert);
atZones.addEventListener("input", convert);
$("now").addEventListener("click", () => {
  atTime.value = String(new s.Instant(s.systemClock.now().seconds));
  convert();
});
chips($("at-chips"), ([, time, ...ids]) => {
  atTime.value = time;
  atZones.value = ids.join("\n");
  convert();
});

// The map: a click names the zones nearest it, each addable to the list.

const mapCanvas = /** @type {HTMLCanvasElement} */ ($("map"));
const pickPanel = $("map-pick");
/** @type {ZoneMap | null} */
let zoneMap = null;

/** The instant the converter shows, or null if its text isn't one. */
function shownInstant() {
  try {
    const text = atTime.value.trim();
    return text.includes("[") ? s.parseZonedDateTime(text).instant : s.parseInstant(text);
  } catch {
    return null;
  }
}

/** Says what's at the picked point: its band, and the nearest zones there now. */
function describePick() {
  if (!zoneMap || !zoneMap.pick) {
    pickPanel.replaceChildren();
    return;
  }
  const { lat, lon } = zoneMap.pick;
  const band = zoneMap.bandAt(lon, lat);
  const heading = document.createElement("p");
  heading.className = "pick-band";
  if (band >= 0) {
    const { zone, places } = zoneMap.bands[band];
    const offset = new s.UtcOffset(Math.round(zone * 3600));
    heading.append("Natural Earth\u2019s band: ");
    heading.appendChild(document.createElement("strong")).textContent = `UTC${offset}`;
    if (places) heading.append(`, ${places}`);
  } else {
    heading.textContent = "No band here.";
  }
  const instant = shownInstant();
  const list = document.createElement("ul");
  list.className = "pick-zones";
  for (const { city, angle: a } of zoneMap.nearest(lat, lon, 3)) {
    const item = list.appendChild(document.createElement("li"));
    const km = Math.round((a * 6371) / 10) * 10;
    const zoned = instant ? instant.toZonedDateTime(s.TimeZone.fromId(city.id)) : null;
    item.appendChild(document.createElement("code")).textContent = city.id;
    item.append(km < 10 ? " (its city is here)" : ` (its city about ${km.toLocaleString("en")} km away)`);
    if (zoned) item.append(`: ${zoned.offset} ${zoned.abbreviation}`);
    if (!zonesListed().includes(city.id)) {
      const add = item.appendChild(document.createElement("button"));
      add.type = "button";
      add.className = "add";
      add.textContent = "Add";
      add.addEventListener("click", () => {
        atZones.value = [...zonesListed(), city.id].join("\n");
        convert();
      });
    }
  }
  pickPanel.replaceChildren(heading, list);
}

/** @param {{ lat: number, lon: number }} point */
function pickAt(point) {
  if (!zoneMap) return;
  zoneMap.pick = { lat: Math.max(-60, Math.min(84, point.lat)), lon: ((((point.lon + 180) % 360) + 360) % 360) - 180 };
  zoneMap.draw();
  describePick();
}

mapCanvas.addEventListener("click", (event) => {
  if (!zoneMap) return;
  const box = mapCanvas.getBoundingClientRect();
  pickAt(zoneMap.at(event.clientX - box.left, event.clientY - box.top));
});
mapCanvas.addEventListener("keydown", (event) => {
  const step = { ArrowLeft: [0, -5], ArrowRight: [0, 5], ArrowUp: [5, 0], ArrowDown: [-5, 0] }[event.key];
  if (!step || !zoneMap) return;
  event.preventDefault();
  const from = zoneMap.pick ?? { lat: 0, lon: 0 };
  pickAt({ lat: from.lat + step[0], lon: from.lon + step[1] });
});

fetch(mapCanvas.dataset.map ?? "")
  .then((response) => response.json())
  .then((packed) => {
    zoneMap = new ZoneMap(mapCanvas, packed);
    $("map-figure").hidden = false;
    // The first zone listed, picked at its city.
    const first = zoneMap.cities.find((city) => city.id === zonesListed()[0]);
    if (first) zoneMap.pick = { lat: first.lat, lon: first.lon };
    convert();
    new ResizeObserver(() => zoneMap?.draw()).observe(mapCanvas);
  });

// The calendar.

const monthZone = input("month-zone");
const monthYear = input("month-year");
const monthMonth = input("month-month");
const monthGrid = $("month-grid");
const monthOutput = $("month-output");
const monthStatus = $("month-status");

/** The month's grid, as a table: each day marked as `sol month` marks it. */
function grid(/** @type {import("./sol.js").Month} */ month) {
  const table = document.createElement("table");
  table.className = "month";
  table.createCaption().textContent = month.title;
  const head = table.createTHead().insertRow();
  for (const name of ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]) head.appendChild(document.createElement("th")).textContent = name;
  const body = table.createTBody();
  let row = body.insertRow();
  for (let k = 0; k < month.firstWeekday; k++) row.insertCell();
  for (const day of month.days) {
    if (row.cells.length === 7) row = body.insertRow();
    const cell = row.insertCell();
    cell.appendChild(document.createElement("span")).textContent = String(day.day);
    if (!day.normal) {
      cell.className = day.skipped ? "skipped" : "odd";
      const note = cell.appendChild(document.createElement("small"));
      note.textContent = day.skipped ? "skipped" : day.length.replace(/^PT/, "").toLowerCase();
      cell.title = day.skipped ? `${day.date} is skipped` : `${day.date} lasts ${day.length}`;
    }
  }
  while (row.cells.length < 7) row.insertCell();
  return table;
}

function showMonth() {
  const args = ["month", monthZone.value.trim(), monthYear.value.trim(), monthMonth.value.trim()];
  const run = show(args, monthOutput, monthStatus);
  if (run.status === 0) {
    const month = monthOf(s, args[1], Number(args[2]), Number(args[3]));
    // The grid and the text are the same days, as the build checks.
    if (monthLines(month).join("\n") + "\n" !== run.stdout) throw new Error("The grid isn't what sol month prints.");
    monthGrid.replaceChildren(grid(month));
  } else {
    monthGrid.replaceChildren();
  }
}

/** @param {number} by months */
function step(by) {
  const index = Number(monthYear.value) * 12 + Number(monthMonth.value) - 1 + by;
  if (!Number.isFinite(index)) return;
  monthYear.value = String(Math.floor(index / 12));
  monthMonth.value = String((((index % 12) + 12) % 12) + 1);
  showMonth();
}

for (const field of [monthZone, monthYear, monthMonth]) field.addEventListener("input", showMonth);
$("month-prev").addEventListener("click", () => step(-1));
$("month-next").addEventListener("click", () => step(1));
chips($("month-chips"), ([, zone, year, month]) => {
  monthZone.value = zone;
  monthYear.value = year;
  monthMonth.value = month;
  showMonth();
});
showMonth();

// The reader.

const readText = input("read-text");
const readOutput = $("read-output");
const read = () => show(["read", readText.value], readOutput);
readText.addEventListener("input", read);
chips($("read-chips"), ([, text]) => {
  readText.value = text;
  read();
});

