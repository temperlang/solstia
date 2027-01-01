// A tour of Solstia, from JavaScript: `sol`, a small command about time.
//
// Given an instant or a zoned date-time and some tz ids, `sol at` prints
// the instant in each zone. `sol transitions` prints a zone's changes of
// offset in a year, `sol month` a month's calendar there, with the days
// that aren't 24 hours long, `sol read` what some text is, and `sol
// between` the exact duration between two times.
//
// The same program exists for each language Solstia supports, and they
// all print the same text for the same arguments. See demos/README.md for
// how to run them.

import process from "node:process";
import {
  Duration,
  Instant,
  InvalidTimeText,
  PlainDate,
  PlainDateTime,
  SolstiaError,
  TimeZone,
  daysInMonth,
  epochDay,
  isLeapYear,
  parseDuration,
  parseInstant,
  parseOffsetDateTime,
  parsePlainDate,
  parsePlainDateTime,
  parseZonedDateTime,
} from "solstia";

const usage = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const oneNanosecond = Duration.ofNanoseconds(1n);
const print = (line) => process.stdout.write(`${line}\n`);

// A Solstia error, and the text it was reading, if any.
class Mistake extends Error {
  constructor(error, text) {
    super(error.message);
    this.error = error;
    this.text = text;
  }
}

// 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
// Epoch days are BigInts, whose % keeps the sign.
function weekdayNumber(date) {
  return Number((((epochDay(date) + 3n) % 7n) + 7n) % 7n);
}

// snippet: at
// An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
function readTime(text) {
  try {
    return text.includes("[") ? parseZonedDateTime(text).instant : parseInstant(text);
  } catch (error) {
    throw error instanceof SolstiaError ? new Mistake(error, text) : error;
  }
}

function at(time, ids) {
  const instant = readTime(time);
  const zones = ids.map((id) => TimeZone.fromId(id));
  print(instant);
  for (const zone of zones) {
    const zoned = instant.toZonedDateTime(zone);
    print(`${zoned} ${zoned.abbreviation}`);
  }
}
// end snippet

// snippet: transitions
// Each change of offset from `start` up to `end`, as the wall clock sees
// it: a gap when it jumps ahead, an overlap when it goes back.
function transitions(zone, start, end) {
  const lines = [];
  let t = zone.nextTransition(start.minus(oneNanosecond));
  while (t !== null && Instant.compare(t, end) < 0) {
    const justBefore = t.minus(oneNanosecond);
    const before = zone.offsetAt(justBefore);
    const after = zone.offsetAt(t);
    const change = after.seconds - before.seconds;
    const kind = change > 0 ? "gap" : "overlap";
    lines.push(
      `${t}: ${t.toOffsetDateTime(before)} ${zone.abbreviationAt(justBefore)} becomes ` +
        `${t.toOffsetDateTime(after)} ${zone.abbreviationAt(t)}, a ${new Duration(BigInt(Math.abs(change)))} ${kind}`,
    );
    t = zone.nextTransition(t);
  }
  return lines;
}
// end snippet

function startOfYear(zone, year) {
  return PlainDateTime.ymdHms(year, 1, 1, 0, 0).atZone(zone).instant;
}

function yearTransitions(id, year) {
  const zone = TimeZone.fromId(id);
  const start = startOfYear(zone, year);
  print(`${id} in ${year}, from ${zone.offsetAt(start)} ${zone.abbreviationAt(start)}`);
  const lines = transitions(zone, start, startOfYear(zone, year + 1));
  print(lines.length ? lines.join("\n") : "no transitions");
}

// snippet: month
function month(id, year, month) {
  const zone = TimeZone.fromId(id);
  const first = PlainDate.ymd(year, month, 1);
  const days = daysInMonth(BigInt(year), month);
  // Each day starts at its first instant there, midnight, or when a gap
  // at midnight ends; a skipped day starts when the next one does.
  const starts = [];
  for (let k = 0; k <= days; k++) starts.push(new PlainDateTime(first.plusDays(k)).atZone(zone).instant);
  const lengths = starts.slice(0, days).map((start, k) => start.until(starts[k + 1]));
  print(`${months[month - 1]} ${year} in ${id}`);
  print(" Mo  Tu  We  Th  Fr  Sa  Su");
  const cells = Array(weekdayNumber(first)).fill("    ");
  lengths.forEach((length, k) => {
    if (length.seconds === 0n) cells.push(" -- ");
    else cells.push(` ${String(k + 1).padStart(2)}${length.seconds === 86400n ? " " : "*"}`);
  });
  for (let row = 0; row < cells.length; row += 7) print(cells.slice(row, row + 7).join("").trimEnd());
  lengths.forEach((length, k) => {
    if (length.seconds === 86400n) return;
    const date = first.plusDays(k);
    print(length.seconds === 0n ? `${date} is skipped` : `${date} lasts ${length}`);
  });
  for (const line of transitions(zone, starts[0], starts[days])) print(line);
}
// end snippet

// snippet: read
// What the text is, tried as each kind it could be.
function read(text) {
  try {
    if (text.includes("[")) {
      const zoned = parseZonedDateTime(text);
      print(`zoned date-time: ${zoned}\ninstant: ${zoned.instant}\nabbreviation: ${zoned.abbreviation}`);
    } else if (/^[+-]?[Pp]/.test(text)) {
      const duration = parseDuration(text);
      print(`duration: ${duration}\nseconds: ${duration.seconds}, nanoseconds: ${duration.nanos}`);
    } else {
      readDateTime(text);
    }
  } catch (error) {
    throw error instanceof SolstiaError ? new Mistake(error, text) : error;
  }
}

function readDateTime(text) {
  let firstError;
  try {
    const seen = parseOffsetDateTime(text);
    const instant = seen.toInstant();
    print(`offset date-time: ${seen}\ninstant: ${instant}\nepoch seconds: ${instant.seconds}`);
    return;
  } catch (error) {
    if (!(error instanceof SolstiaError)) throw error;
    firstError = error;
  }
  try {
    const plain = parsePlainDateTime(text);
    print(`plain date-time: ${plain}\nweekday: ${weekdays[weekdayNumber(plain.date)]}`);
    return;
  } catch (error) {
    if (!(error instanceof SolstiaError)) throw error;
  }
  let date;
  try {
    date = parsePlainDate(text);
  } catch (error) {
    // The mistake as a date-time with its offset, the fullest form.
    throw error instanceof SolstiaError ? firstError : error;
  }
  print(`plain date: ${date}\nweekday: ${weekdays[weekdayNumber(date)]}\nepoch day: ${epochDay(date)}`);
  print(`leap year: ${isLeapYear(date.year) ? "yes" : "no"}`);
}
// end snippet

// snippet: between
function between(a, b) {
  const duration = readTime(a).until(readTime(b));
  print(`duration: ${duration}\nseconds: ${duration.seconds}`);
}
// end snippet

function main() {
  const args = process.argv.slice(2);
  const command = args[0] ?? "";
  try {
    if (command === "at" && args.length >= 3) at(args[1], args.slice(2));
    else if (command === "transitions" && args.length === 3) yearTransitions(args[1], Number.parseInt(args[2], 10));
    else if (command === "month" && args.length === 4) month(args[1], Number.parseInt(args[2], 10), Number.parseInt(args[3], 10));
    else if (command === "read" && args.length === 2) read(args[1]);
    else if (command === "between" && args.length === 3) between(args[1], args[2]);
    else {
      process.stderr.write(usage);
      return 2;
    }
  } catch (found) {
    if (!(found instanceof Mistake || found instanceof SolstiaError)) throw found;
    const mistake = found instanceof Mistake ? found : new Mistake(found);
    process.stderr.write(`sol: ${mistake.error.message}\n`);
    // Where in the text, in code points.
    if (mistake.error instanceof InvalidTimeText && mistake.text !== undefined) {
      process.stderr.write(`  ${mistake.text}\n  ${" ".repeat(mistake.error.position)}^\n`);
    }
    return 2;
  }
  return 0;
}

process.exitCode = main();
