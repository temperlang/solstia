# Plan

Solstia is time in pure Temper: one source, the same results in C++,
C#, Java, JavaScript, Lua, Python, and Rust. Phase 1 and phase 2's
zones are built (see [Status](#status)); the rest is a plan, and open
to change.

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

- **Calendar** (`calendar.temper.md`): Solstia's own `PlainDate`,
  converting to and from std's `Date`; proleptic Gregorian leap years,
  month lengths, and epoch days both ways (Hinnant's algorithms), with
  astronomical years from -100 billion to +100 billion (see
  [vast time](time-range.md)).
- **Values** (`values.temper.md`): `Instant` (Int64 seconds and Int
  nanos since the epoch, as protobuf's `Timestamp`, over the same
  years, exact to the nanosecond), `Duration` (the same, one sign, up
  to the whole range), `UtcOffset` (seconds, to ±23:59:59), `PlainTime`,
  `PlainDateTime`, and `OffsetDateTime`; each checked when made, with
  arithmetic (instant ± duration, differences, duration sums), `compare`
  and `equals`, conversions between them, and JSON as their text.
- **Text** (`text.temper.md`): RFC 3339 and ISO 8601 for every type,
  extended and basic forms, ISO 8601's expanded years (`+010000`,
  `-000044`), `.` or `,` fractions to nanoseconds, `Z`
  and offsets with seconds, leap seconds read as :59, ISO 8601
  durations in hours, minutes, and seconds; formatting with the basic
  form and fixed digits as options.
- **Clocks** (`clock.temper.md`): a `Clock` interface with `now()` and
  `today(offset)`, the system clock connected on every backend, and a
  fixed clock for tests.
- **Zones** (`zones.temper.md`, `zoned.temper.md`, and the generated
  `tzdb.temper.md`): the tz database 2026f, all 345 zones and 253
  links with full history, packed by `scripts/tzdb.py` (113 KB of
  source); `TimeZone` (`fromId`, `fromOffset`, `offsetAt`,
  `abbreviationAt`, `possibleInstants`, `instantOf`, `nextTransition`,
  `previousTransition`), `Disambiguation`, and `ZonedDateTime`
  (instant, zone, date-time, offset, abbreviation; RFC 9557 text both
  ways and JSON, `compare` and `equals`, exact and calendar
  arithmetic). Before a zone's first transition, its first offset
  (local mean time); after its last, its POSIX rule, to the end of the
  range. Checked against Python's `zoneinfo` on the same data
  (`tzdb-oracle.temper.md`, generated), transitions included.
- **Date arithmetic:** `plusDays`, `plusMonths`, and `plusYears` on
  `PlainDate` and `PlainDateTime`, taking the month's last day past
  its end.

## Decisions

1. **Vast time** (Tom, 2026-12-31): "even much further into the past
   or future" than years 1 to 9999, for "modern calendaring or
   scientific needs, without having to jump hoops", and efficient.
   The range must hold the history of the universe, with no sudden
   loss of precision for "things that actually exist in time". Built
   before phase 2: years -100 billion to +100 billion in every type,
   `Int64` years, epoch days, and seconds, exact to the nanosecond,
   with clear range errors past the ends and no wrapping. Int64 is
   enough (±292 billion years of nanoseconds); no big integers. The
   numbers and costs are in [vast time](time-range.md). std/temporal
   may choose differently.
2. **Solstia's own `PlainDate`** is the civil date (Temporal's name),
   since std's `Date` holds only years 1 to 9999 on Python and C#;
   `PlainDate.fromDate` and `toDate` convert, and `toDate` throws
   outside years 1 to 9999 on every backend. Years are astronomical
   (0 is 1 BCE) and written in ISO 8601's expanded form outside 0 to
   9999.
3. **Leap seconds:** second 60 reads as 59 with its fraction, as JS
   Temporal and java.time read it; Solstia's instants count none, and
   text never has 60 back. Leap seconds, both signs, are wanted later,
   even for modern uses (Tom): UTC with leap seconds as a time scale
   of its own, the same `Int64` seconds and nanos, with a leap second
   table and 23:59:60 in its text (see
   [vast time](time-range.md#scientific-time-and-leap-seconds)).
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
   `nanosecond`). Factories are `fromHours`, `ymd`, and `ymdHms` (see
   decision 13).
10. **Breaking changes are fine before 1.0** "if that makes things
    cleaner" (Tom); details, such as how Solstia re-exports types std
    adopts, can wait.
11. **No host types in Solstia.** std/temporal "likely should"
    connect its types to host ones in many cases; Solstia needn't, and
    stays pure Temper with its own precision and range on every
    backend.
12. **Time zone tables** (Tom, 2026-12-31): Solstia bundles the full
    tz history, all zones and links, about 115 KB (see
    [tz-size](tz-size.md)). std likely shouldn't, since it wants small
    JS by default: host databases where there are any, and a smaller
    table, if any, where not.
13. **`Int` years in factories** (Tom, 2026-12-31: "ok to need to say
    2026i64", with helpers that don't): constructors take the fields'
    own types (`new PlainDate(2026i64, 12, 31)`), and the factories
    take an `Int` year (±2.1 billion), so common dates need no suffix:
    `PlainDate.ymd(2026, 12, 31)`, and
    `PlainDateTime.ymdHms(2026, 12, 31, 9, 30)`, whose hour and minute
    are needed and second and nanosecond not (Tom, 2026-12-31: `ymd`,
    and `ymdHms` in two word sections). `of` can't be a name: it's a
    Temper infix operator, and a static member named `of` is "Not
    supported yet"; `from` would be `from_` in Python. Temper's
    `@overload` would give the two forms different names in every
    backend (`fromFieldsInt`, `from_fields_int64`), and C++, C#, Java,
    Python, Rust, and Lua callers can already pass a plain `2026` to
    the constructor; JavaScript's `bigint` years are the other reason
    for the factory.
14. **Gaps and overlaps** as JS Temporal resolves them, with its four
    choices and its default, `compatible` (also java.time's and RFC
    5545's): a skipped wall time moves ahead by the gap, a repeated one
    takes the earlier instant; `earlier`, `later`, and `reject` say
    otherwise. Zone ids match exactly (Temporal ignores case), and a
    link keeps its own id, as in Temporal and java.time.
15. **Reading RFC 9557** as JS Temporal's `ZonedDateTime.from` does by
    default: an offset the zone doesn't have at that wall time is an
    error (Temporal's `offset: 'reject'`; its `use`, `ignore`, and
    `prefer` are left out until wanted), and it picks the instant in an
    overlap; an offset to the minute matches the zone's rounded, as
    Temporal writes offsets; `Z` (and `-00:00`) gives the instant
    exactly; with no offset, a `Disambiguation`. Only the ISO calendar
    annotation is read; other elective annotations are ignored, and
    critical ones are errors, as RFC 9557 asks.
16. **Zoned order and equality:** `compare` by instant, then by zone
    id in code-point order (Temper's `<=>` on strings), so `equals` (the
    same instant and zone id) is exactly `compare` giving 0, as
    decision 8 has it. JS Temporal's `compare` looks at the instant
    only, though its `equals` also wants the same zone.
17. **Zoned arithmetic** as JS Temporal's: days, months, and years on
    the wall time, then read in the zone with a `Disambiguation`
    (default `compatible`; java.time keeps the old offset where it
    can), and `Duration`s on the instant. Amounts are `Int`s, as the
    factories' years (±5.8 million years of days); months and years
    take the month's last day past its end (Temporal's `constrain`, and
    java.time's). Periods, combining them, and rejecting at month ends
    wait for phase 3.
18. **Transitions** are changes of offset, as Temporal's
    `getTimeZoneTransition` and java.time's `nextTransition` count them:
    `nextTransition(instant)` is the first after it, and
    `previousTransition(instant)` the last before it, or null. A change
    of abbreviation alone isn't one.
19. **Visibility:** written as if every backend keeps private
    constructors private (Tom, 2026-12-31), so `TimeZone` and its
    `ZoneRule` have private ones. At the pinned compiler, C# makes them
    public (t300, fixed by Temper's #733), and a public constructor
    can't take the internal `ZoneRule` (CS0051). So for now `TimeZone`'s
    constructor takes the rule's encoded text and reads the `ZoneRule`
    itself; once the pin includes #733, it can take the `ZoneRule`.

## Toward std/temporal

Temper's plans for std/temporal (2026-12): every type ISO 8601 names,
the current-date functions moved into a `Clock`, and a `TimeZone` that
maps instants and date-times. Solstia prototypes the first two, but
it may part ways with std where their goals differ (Tom, 2026-12-31):

- **Where they split:** range (Solstia's years ±100 billion over its
  own `PlainDate`; std perhaps the hosts' years 1 to 9999 over its
  `Date`), host types (std connected, Solstia pure), and time zone
  data (Solstia's full bundled tables; std likely host databases, to
  keep its JS small). Solstia may break its API to
  stay clean, so std taking its types is a starting point, not a
  promise of identical classes.
- **What std could adopt with little change:** `PlainDate` (or its
  shape, on std's `Date`), `Instant`, `Duration`,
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

2. **Zones.** Built: the generator, tables, `TimeZone` with its
   transitions, gaps and folds, and `ZonedDateTime` with RFC 9557 text
   both ways, JSON, order, and arithmetic. Left: a zone provider
   interface with host providers where hosts have a database, and
   whether `fromId` ignores case. Celvet, a Temper CEL library, then
   uses Solstia's zones. Site: a parser playground and a DST-gap
   explorer.
3. **Calendar arithmetic.** Periods (`P1Y2M3D`), constrain or reject
   at month ends, differences, ISO week dates, ordinal dates,
   year-months and month-days, intervals, locale-free format patterns.
4. **Time scales.** The leap second table (with its expiry, and both
   signs), UTC with leap seconds, TAI, TT, GPS, exact Julian dates
   (scoped in [vast time](time-range.md#scientific-time-and-leap-seconds)).
5. **Recurrence.** RFC 5545 RRULE with EXDATE and RDATE; iCalendar
   files in a library of their own.

## Leave out

Non-Gregorian calendars, localized formatting and parsing (CLDR),
natural-language dates, holiday calendars, zones from locations, UT1,
and mutable date types.

## Open questions

None now: vast time and zone data are decided (decisions 1, 2, and
12).
