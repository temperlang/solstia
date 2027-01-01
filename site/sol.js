// @ts-check
// Solstia for the page (app.js) and, the same way, in Node for the build
// (playground-node.mjs), which checks what `sol` gives here against the
// tour's transcript in every language.
//
// `sol` is the tour's program, line for line. The page shows its text
// beside the map, the calendar, and the reader, and draws the calendar
// from `monthOf`, the same days `sol month` prints.

/**
 * Solstia's JavaScript build, as the page's import map loads it.
 *
 * @typedef {Record<string, any>} Solstia
 */

/**
 * What `sol` printed, and its exit status.
 *
 * @typedef {{ stdout: string, stderr: string, status: number }} Run
 */

/**
 * A day of a month: its number, its date's text, its length's text, and
 * whether it's 24 hours long or skipped.
 *
 * @typedef {{ day: number, date: string, length: string, normal: boolean, skipped: boolean }} Day
 */

/**
 * A month in a zone: its title, the weekday of its first day (0 for
 * Monday), its days, and its transitions, as `sol month` prints them.
 *
 * @typedef {{ title: string, firstWeekday: number, days: Day[], transitions: string[] }} Month
 */

export const USAGE = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** A Solstia error, and the text it was reading, if any. */
export class Mistake extends Error {
  /**
   * @param {any} error
   * @param {string} [text]
   */
  constructor(error, text) {
    super(error.message);
    this.error = error;
    this.text = text;
  }
}

/**
 * Calls `f`, with a Solstia error thrown as a mistake in `text`.
 *
 * @template T
 * @param {Solstia} s
 * @param {string | undefined} text
 * @param {() => T} f
 * @returns {T}
 */
export function reading(s, text, f) {
  try {
    return f();
  } catch (error) {
    throw error instanceof s.SolstiaError ? new Mistake(error, text) : error;
  }
}

/**
 * What the tour prints for a mistake: its message, and for text, where.
 *
 * @param {Solstia} s
 * @param {Mistake} mistake
 */
export function mistakeText(s, mistake) {
  let out = `sol: ${mistake.error.message}\n`;
  // Where in the text, in code points.
  if (mistake.error instanceof s.InvalidTimeText && mistake.text !== undefined) {
    out += `  ${mistake.text}\n  ${" ".repeat(mistake.error.position)}^\n`;
  }
  return out;
}

/**
 * 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
 * Epoch days are BigInts, whose % keeps the sign.
 *
 * @param {Solstia} s
 * @param {any} date
 */
export function weekdayNumber(s, date) {
  return Number((((s.epochDay(date) + 3n) % 7n) + 7n) % 7n);
}

/**
 * An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
 *
 * @param {Solstia} s
 * @param {string} text
 */
export function readTime(s, text) {
  return reading(s, text, () => (text.includes("[") ? s.parseZonedDateTime(text).instant : s.parseInstant(text)));
}

/**
 * What `sol at` prints: the instant, then it in each zone.
 *
 * @param {Solstia} s
 * @param {any} instant
 * @param {any[]} zones
 */
export function atLines(s, instant, zones) {
  return [String(instant), ...zones.map((zone) => {
    const zoned = instant.toZonedDateTime(zone);
    return `${zoned} ${zoned.abbreviation}`;
  })];
}

/**
 * Each change of offset from `start` up to `end`, as the wall clock sees
 * it: a gap when it jumps ahead, an overlap when it goes back.
 *
 * @param {Solstia} s
 * @param {any} zone
 * @param {any} start
 * @param {any} end
 * @returns {string[]}
 */
export function transitions(s, zone, start, end) {
  const oneNanosecond = s.Duration.ofNanoseconds(1n);
  const lines = [];
  let t = zone.nextTransition(start.minus(oneNanosecond));
  while (t !== null && s.Instant.compare(t, end) < 0) {
    const justBefore = t.minus(oneNanosecond);
    const before = zone.offsetAt(justBefore);
    const after = zone.offsetAt(t);
    const change = after.seconds - before.seconds;
    const kind = change > 0 ? "gap" : "overlap";
    lines.push(
      `${t}: ${t.toOffsetDateTime(before)} ${zone.abbreviationAt(justBefore)} becomes ` +
        `${t.toOffsetDateTime(after)} ${zone.abbreviationAt(t)}, a ${new s.Duration(BigInt(Math.abs(change)))} ${kind}`,
    );
    t = zone.nextTransition(t);
  }
  return lines;
}

/**
 * @param {Solstia} s
 * @param {any} zone
 * @param {number} year
 */
function startOfYear(s, zone, year) {
  return s.PlainDateTime.ymdHms(year, 1, 1, 0, 0).atZone(zone).instant;
}

/**
 * What `sol transitions` prints.
 *
 * @param {Solstia} s
 * @param {string} id
 * @param {number} year
 */
export function yearLines(s, id, year) {
  const zone = s.TimeZone.fromId(id);
  const start = startOfYear(s, zone, year);
  const lines = transitions(s, zone, start, startOfYear(s, zone, year + 1));
  return [`${id} in ${year}, from ${zone.offsetAt(start)} ${zone.abbreviationAt(start)}`, ...(lines.length ? lines : ["no transitions"])];
}

/**
 * A month in a zone. Each day starts at its first instant there,
 * midnight, or when a gap at midnight ends; a skipped day starts when the
 * next one does.
 *
 * @param {Solstia} s
 * @param {string} id
 * @param {number} year
 * @param {number} month
 * @returns {Month}
 */
export function monthOf(s, id, year, month) {
  const zone = s.TimeZone.fromId(id);
  const first = s.PlainDate.ymd(year, month, 1);
  const count = s.daysInMonth(BigInt(year), month);
  const starts = [];
  for (let k = 0; k <= count; k++) starts.push(new s.PlainDateTime(first.plusDays(k)).atZone(zone).instant);
  /** @type {Day[]} */
  const days = [];
  for (let k = 0; k < count; k++) {
    const length = starts[k].until(starts[k + 1]);
    days.push({
      day: k + 1,
      date: String(first.plusDays(k)),
      length: String(length),
      normal: length.seconds === 86400n,
      skipped: length.seconds === 0n,
    });
  }
  return {
    title: `${MONTHS[month - 1]} ${year} in ${id}`,
    firstWeekday: weekdayNumber(s, first),
    days,
    transitions: transitions(s, zone, starts[0], starts[count]),
  };
}

/**
 * What `sol month` prints for a month.
 *
 * @param {Month} month
 */
export function monthLines(month) {
  const lines = [month.title, " Mo  Tu  We  Th  Fr  Sa  Su"];
  const cells = Array(month.firstWeekday).fill("    ");
  for (const day of month.days) {
    cells.push(day.skipped ? " -- " : ` ${String(day.day).padStart(2)}${day.normal ? " " : "*"}`);
  }
  for (let row = 0; row < cells.length; row += 7) lines.push(cells.slice(row, row + 7).join("").trimEnd());
  for (const day of month.days) {
    if (!day.normal) lines.push(day.skipped ? `${day.date} is skipped` : `${day.date} lasts ${day.length}`);
  }
  return [...lines, ...month.transitions];
}

/**
 * What `sol read` prints: what the text is, tried as each kind it could
 * be.
 *
 * @param {Solstia} s
 * @param {string} text
 * @returns {string[]}
 */
export function readLines(s, text) {
  return reading(s, text, () => {
    if (text.includes("[")) {
      const zoned = s.parseZonedDateTime(text);
      return [`zoned date-time: ${zoned}`, `instant: ${zoned.instant}`, `abbreviation: ${zoned.abbreviation}`];
    }
    if (/^[+-]?[Pp]/.test(text)) {
      const duration = s.parseDuration(text);
      return [`duration: ${duration}`, `seconds: ${duration.seconds}, nanoseconds: ${duration.nanos}`];
    }
    let firstError;
    try {
      const seen = s.parseOffsetDateTime(text);
      const instant = seen.toInstant();
      return [`offset date-time: ${seen}`, `instant: ${instant}`, `epoch seconds: ${instant.seconds}`];
    } catch (error) {
      if (!(error instanceof s.SolstiaError)) throw error;
      firstError = error;
    }
    try {
      const plain = s.parsePlainDateTime(text);
      return [`plain date-time: ${plain}`, `weekday: ${WEEKDAYS[weekdayNumber(s, plain.date)]}`];
    } catch (error) {
      if (!(error instanceof s.SolstiaError)) throw error;
    }
    let date;
    try {
      date = s.parsePlainDate(text);
    } catch (error) {
      // The mistake as a date-time with its offset, the fullest form.
      throw error instanceof s.SolstiaError ? firstError : error;
    }
    return [
      `plain date: ${date}`,
      `weekday: ${WEEKDAYS[weekdayNumber(s, date)]}`,
      `epoch day: ${s.epochDay(date)}`,
      `leap year: ${s.isLeapYear(date.year) ? "yes" : "no"}`,
    ];
  });
}

/**
 * What `sol between` prints.
 *
 * @param {Solstia} s
 * @param {string} a
 * @param {string} b
 */
export function betweenLines(s, a, b) {
  const duration = readTime(s, a).until(readTime(s, b));
  return [`duration: ${duration}`, `seconds: ${duration.seconds}`];
}

/**
 * Runs `sol` with these arguments, as the tour does, giving what it
 * printed.
 *
 * @param {Solstia} s
 * @param {string[]} args
 * @returns {Run}
 */
export function sol(s, args) {
  const command = args[0] ?? "";
  const number = (/** @type {string} */ text) => (/^-?\d+$/.test(text) ? Number(text) : NaN);
  try {
    /** @type {string[] | null} */
    let lines = null;
    if (command === "at" && args.length >= 3) {
      const instant = readTime(s, args[1]);
      lines = atLines(s, instant, args.slice(2).map((id) => s.TimeZone.fromId(id)));
    } else if (command === "transitions" && args.length === 3 && !Number.isNaN(number(args[2]))) {
      lines = yearLines(s, args[1], number(args[2]));
    } else if (command === "month" && args.length === 4 && !Number.isNaN(number(args[2])) && !Number.isNaN(number(args[3]))) {
      lines = monthLines(monthOf(s, args[1], number(args[2]), number(args[3])));
    } else if (command === "read" && args.length === 2) {
      lines = readLines(s, args[1]);
    } else if (command === "between" && args.length === 3) {
      lines = betweenLines(s, args[1], args[2]);
    }
    if (lines === null) return { stdout: "", stderr: USAGE, status: 2 };
    return { stdout: lines.map((line) => `${line}\n`).join(""), stderr: "", status: 0 };
  } catch (error) {
    if (error instanceof Mistake) return { stdout: "", stderr: mistakeText(s, error), status: 2 };
    if (error instanceof s.SolstiaError) return { stdout: "", stderr: mistakeText(s, new Mistake(error)), status: 2 };
    throw error;
  }
}
