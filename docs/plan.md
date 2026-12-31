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
  arithmetic (instant ± duration, differences, duration sums), `compare`
  and `equals`, conversions between them, and JSON as their text.
- **Text** (`text.temper.md`): RFC 3339 and ISO 8601 for every type,
  extended and basic forms, `.` or `,` fractions to nanoseconds, `Z`
  and offsets with seconds, leap seconds read as :59, ISO 8601
  durations in hours, minutes, and seconds; formatting with the basic
  form and fixed digits as options.
- **Clocks** (`clock.temper.md`): a `Clock` interface with `now()` and
  `today(offset)`, the system clock connected on every backend, and a
  fixed clock for tests.

## Decisions

1. **Vast time is the goal** (Tom, 2026-12-31): "even much further
   into the past or future" than years 1 to 9999; bigints would be
   ideal if Temper had them. Solstia's core types should serve
   "modern calendaring or scientific needs, without having to jump
   hoops", and efficiency still matters, so the design needs care.
   std/temporal may choose differently. Phase 1 still has years 1 to
   9999 (std's `Date`'s range on every backend, and protobuf's) until
   Tom has read the design in [time-range](time-range.md).
2. **std's `Date` is the civil date** for now, not a class of
   Solstia's own; [time-range](time-range.md) proposes Solstia's own
   `PlainDate` to reach past std's range.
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
8. **Equality:** each value type has an `equals` method, true
   exactly when `compare` gives 0 (an `OffsetDateTime` equals only the
   same date-time at the same offset, as in java.time). Operators
   (`==`) wait for Temper's value equality (Tom: "we can make equals
   methods now and worry operators later"). In Java and C# they're
   overloads, not overrides of `Object.equals`, so host hash maps
   still key these by identity.
9. **Names:** JS Temporal's (`Instant`, `PlainTime`, `PlainDateTime`)
   and java.time's where Temporal has none (`OffsetDateTime`,
   `UtcOffset` for `ZoneOffset`); amounts are plural (`seconds`,
   `nanos`, as protobuf) and civil fields singular (`hour`,
   `nanosecond`). Factories are `fromHours` and `fromFields`, since
   `of` isn't a usable method name in Temper.
10. **Breaking changes are fine before 1.0** "if that makes things
    cleaner" (Tom); details, such as how Solstia re-exports types std
    adopts, can wait.
11. **No host types in Solstia.** std/temporal "likely should"
    connect its types to host ones in many cases; Solstia needn't, and
    stays pure Temper with its own precision and range on every
    backend.
12. **Time zone tables:** how much history to bundle waits on size
    estimates (Tom), now in [tz-size](tz-size.md); Solstia and std
    may decide differently.

## Toward std/temporal

Temper's plans for std/temporal (2026-12): every type ISO 8601 names,
the current-date functions moved into a `Clock`, and a `TimeZone` that
maps instants and date-times. Solstia prototypes the first two, but
it may part ways with std where their goals differ (Tom, 2026-12-31):

- **Where they may split:** range (Solstia vast, std perhaps the
  hosts' years 1 to 9999), host types (std connected, Solstia pure),
  and time zone data (bundled tables in Solstia, perhaps host
  databases or a smaller table in std). Solstia may break its API to
  stay clean, so std taking its types is a starting point, not a
  promise of identical classes.
- **What std could adopt with little change:** `Instant`, `Duration`,
  `UtcOffset`, `PlainTime`, `PlainDateTime`, `OffsetDateTime`, `Clock`,
  `FixedClock`, the system clock, `SolstiaError` (as std's
  `TemporalError`), and RFC 3339 / ISO 8601 parsing and formatting.
- **Kept easy to move:** immutable classes, public fields only, no
  subclassing, no caches; each `toString` and JSON is the ISO 8601
  text, so stored data survives a move; behavior in methods that use
  only public fields and in plain functions. A move is: copy the
  classes into std and connect them to host types where that pays
  (`java.time.Instant`, `datetime`, `DateTimeOffset`, Temporal). If
  std's range or precision ends up narrower, Solstia keeps its own
  types and converts.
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
   GPS, exact Julian dates (scoped in [time-range](time-range.md#scientific-time)).
5. **Recurrence.** RFC 5545 RRULE with EXDATE and RDATE; iCalendar
   files in a library of their own.

## Leave out

Non-Gregorian calendars, localized formatting and parsing (CLDR),
natural-language dates, holiday calendars, zones from locations, UT1,
and mutable date types.

## Open questions

1. **Vast time:** take [time-range](time-range.md)'s recommendation
   (years ±999,999,999 over Solstia's own `PlainDate`, instants as
   now) before phase 2?
2. **Zone data by default:** [tz-size](tz-size.md) recommends full
   history in Solstia; which default suits std?
