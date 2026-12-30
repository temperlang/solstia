# Plan

Solstia is time in pure Temper: one source, the same results in C++,
C#, Java, JavaScript, Lua, Python, and Rust. Phase 1 is built (see
[Status](#status)); the rest is a plan, and open to change.

## Why

Time code breaks quietly. Each language parses RFC 3339 a little
differently (lower-case `t`, a space for `T`, comma fractions, leap
seconds, more than nine digits), keeps a different precision
(milliseconds in JavaScript, microseconds in Python), and, later, has
its own copy of the time zone database, or none (Lua, Rust). Code that
checks "is this token expired?" or "9:00 every weekday in Berlin"
should agree in a Python backend, a JavaScript frontend, and a Lua
gateway.

## Principles

- **Pure Temper first.** `@connected` only with a pure fallback: the
  system clock is the only host call, and falls back to std's
  `Date.today()`.
- **Exact.** Integers everywhere: seconds and nanoseconds, never
  floating point, so every backend gives the same bits.
- **Strict, and say so.** Each parser reads what [text](../src/text.temper.md#whats-read)
  lists and nothing more, and errors give the position.
- **Separate what differs.** Exact durations aren't calendar periods;
  plain date-times aren't instants; offsets aren't zones.
- **Conformance from authoritative sources**, with attribution, on
  every backend.

## Status

Built and tested on all seven backends, plus Temper's interpreter, Lua
5.1, and LuaJIT:

- **Calendar** (`calendar.temper.md`): proleptic Gregorian leap years,
  month lengths, and epoch days both ways (Hinnant's algorithms), over
  std's `Date`.
- **Values** (`values.temper.md`): `Instant` (Int64 seconds and Int
  nanos since the epoch, as protobuf's `Timestamp`), `Duration` (the
  same, one sign), `UtcOffset` (seconds, to ±23:59:59), `PlainTime`,
  `PlainDateTime`, and `OffsetDateTime`; each checked when made, with
  arithmetic (instant ± duration, differences, duration sums), `compare`,
  conversions between them, and JSON as their text.
- **Text** (`text.temper.md`): RFC 3339 and ISO 8601 for every type,
  extended and basic forms, `.` or `,` fractions to nanoseconds, `Z`
  and offsets with seconds, leap seconds read as :59, ISO 8601
  durations in hours, minutes, and seconds; formatting with the basic
  form and fixed digits as options.
- **Clocks** (`clock.temper.md`): a `Clock` interface with `now()` and
  `today(offset)`, the system clock connected on every backend, and a
  fixed clock for tests.

## Decisions

1. **Years 1 to 9999.** std's `Date` is Python's `datetime.date` and
   C#'s `DateTime` there, which have no year 0 or before, so a wider
   range would give different answers by language. It's also
   protobuf's `Timestamp` range, Celvet's, and RFC 3339's but for
   year 0000. ISO 8601's expanded years (`+001985`) aren't read.
2. **std's `Date` is the civil date**, not a class of Solstia's own, so
   dates are the native ones std connects on each backend.
3. **Leap seconds:** second 60 reads as 59 with its fraction, as JS
   Temporal and java.time read it; Solstia's instants count none, and
   text never has 60 back. A leap second table comes with time scales
   (phase 4).
4. **`-00:00` reads as UTC**; RFC 3339's "local offset unknown" isn't
   kept, as in java.time.
5. **One form per value:** a date's form, extended or basic, is its
   time's and offset's, as ISO 8601 asks. Hours alone (`T09`) and
   `24:00` aren't read.
6. **Durations have no days.** `P1D` is an error, since a day isn't
   always 24 hours; periods come in phase 3. Durations are written in
   hours, minutes, and seconds with a leading sign (`-PT1H30M`), as
   java.time's units and ISO 8601-2's sign; only seconds take a
   fraction.
7. **Fractions:** written with as many digits as needed (JS Temporal's
   `auto`), or a fixed count cut toward zero; read with 1 to 9 digits,
   more is an error (Celvet, as cel-go, drops them).
8. **Equality is `compare(a, b) == 0`** for now; value equality waits
   for Temper's own design (`==` on classes).
9. **Names:** JS Temporal's (`Instant`, `PlainTime`, `PlainDateTime`)
   and java.time's where Temporal has none (`OffsetDateTime`,
   `UtcOffset` for `ZoneOffset`); amounts are plural (`seconds`,
   `nanos`, as protobuf) and civil fields singular (`hour`,
   `nanosecond`). Factories are `fromHours` and `fromFields`, since
   `of` isn't a usable method name in Temper.

## Toward std/temporal

Temper's plans for std/temporal (2026-12): every type ISO 8601 names,
the current-date functions moved into a `Clock`, and a `TimeZone` that
maps instants and date-times. Solstia prototypes the first two, so
std can take them with little change:

- **What std could adopt as is:** `Instant`, `Duration`, `UtcOffset`,
  `PlainTime`, `PlainDateTime`, `OffsetDateTime`, `Clock`,
  `FixedClock`, the system clock, `SolstiaError` (as std's
  `TemporalError`), and RFC 3339 / ISO 8601 parsing and formatting.
- **Kept easy to move:** immutable classes, public fields only, no
  subclassing, no caches; each `toString` and JSON is the ISO 8601
  text, so stored data survives a move; behavior in methods that use
  only public fields and in plain functions. A move is: copy the
  classes into std, connect them to host types where that pays
  (`java.time.Instant`, `datetime`, `DateTimeOffset`, Temporal), and
  have Solstia import them.
- **What it found for std:** `Date`'s year range differs by
  backend; `today()` has no offset (Solstia's `Clock.today(offset)`);
  `dayOfWeek`'s doc table calls 3 Monday; and `yearsBetween`'s
  results for negative ranges.
- **What stays in Solstia:** the time zone database tables and
  providers (their size and release cadence don't suit std),
  `ZonedDateTime`, periods and month-end rules, ISO week and ordinal
  dates, time scales, and recurrence. If std defines `TimeZone`, these
  implement it.

## Later phases

2. **Zones.** A generator from a pinned release of the tz database
   (github.com/eggert/tz, public domain) to compact tables, decoded
   lazily, one zone at a time; a zone provider interface with host
   providers where hosts have a database; `ZonedDateTime`; gaps and
   folds with an explicit choice (compatible, earlier, later, reject);
   RFC 9557 (`[Europe/Berlin]`). Celvet, a Temper CEL library, then
   uses Solstia's zones. Site: a parser playground and a DST-gap explorer.
3. **Calendar arithmetic.** Periods (`P1Y2M3D`), constrain or reject
   at month ends, differences, ISO week dates, ordinal dates,
   year-months and month-days, intervals, locale-free format patterns.
4. **Time scales.** The leap second table (with its expiry), TAI, TT,
   GPS, Julian dates.
5. **Recurrence.** RFC 5545 RRULE with EXDATE and RDATE; iCalendar
   files in a library of their own.

## Leave out

Non-Gregorian calendars, localized formatting and parsing (CLDR),
natural-language dates, holiday calendars, zones from locations, UT1,
and mutable date types.

## Open questions

1. **Re-export:** when std adopts the types, can Solstia re-export
   them, or do users change imports (fine while beta)?
2. **Years before 1:** if std settles on a wider `Date` range on every
   backend, should Solstia widen to -9999 (with expanded years in
   text)?
3. **Equality:** `equals` methods now, or wait for Temper's value
   equality?
4. **Host types:** should a later std connect `Instant` to each host's
   instant (`java.time.Instant`, `datetime`), given Python's and
   JavaScript's lower precision?
5. **Tz table size** per backend, and full history or since 1970 by
   default (phase 2).
