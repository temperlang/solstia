# Vast time

How far Solstia's values could reach, past phase 1's years 1 to 9999,
and what it costs. A design for review: nothing here is built yet.

The goal (see [the plan](plan.md#decisions)): time "much further into
the past or future", usable for modern calendaring and for science
"without having to jump hoops", and still efficient.

## What integers reach

| Count | `Int` (32 bits) | `Int64` |
| --- | --- | --- |
| Years | ±2.1 billion | — |
| Days since 1970 | ±5.9 million years | ±25 quadrillion years |
| Seconds since 1970 | 1901 to 2038 | ±292 billion years |
| Milliseconds | ±25 days | ±292 million years |
| Nanoseconds | ±2.1 seconds | ±292 years (1677 to 2262) |

A `Float64` holds whole seconds exactly to ±285 million years, but its
fractions shrink with size: a Unix time near 2026 is good to 238 ns,
a Julian date to 40 µs.

What others reach:

| Library | Range | Resolution |
| --- | --- | --- |
| Python `datetime`, and std's `Date` there | years 1 to 9999 | µs |
| C# `DateTime`, and std's `Date` there | years 1 to 9999 | 100 ns |
| RFC 3339 | years 0 to 9999 | any |
| protobuf `Timestamp`, CEL | years 1 to 9999 | ns |
| JS Temporal | years -271,821 to 275,760 (±10⁸ days) | ns |
| Rust chrono | about ±262,000 years | ns |
| java.time `Instant` | years ±1,000,000,000 | ns |
| java.time `LocalDate` | years ±999,999,999 | days |
| Phase 1 Solstia | years 1 to 9999 | ns |

## How Temper's integers run

`Int` is a native number everywhere. `Int64` is native in C++, C#,
Java, and Rust, and in Lua 5.3 and up; a Python `int` with wrapping
helpers; a JS `bigint`, clamped after each operation; and in Lua 5.1
and LuaJIT, a table of two 32-bit halves with metamethods, so each
operation allocates. Phase 1 already keeps `Instant` and `Duration`
seconds in an `Int64`, so those costs are paid today; the question is
only what a wider range adds.

## Options

1. **Keep years 1 to 9999.** No work, and std's `Date` stays the civil
   date. Misses the goal.
2. **Temporal's range** (about ±271,821 years). Matches JS, but it's an
   arbitrary line (10⁸ days of milliseconds in a double) and still
   short of geology or astronomy.
3. **Years ±999,999,999, as java.time's `LocalDate`.** Instants and
   durations keep their shape (`Int64` seconds and `Int` nanos), with
   wider bounds; years stay an `Int`; dates need a class of Solstia's
   own, since std's `Date` can't hold them on Python or C#.
4. **Instants to `Int64`'s limit** (±292 billion years) with dates
   narrower. Then an instant may have no date, which breaks the
   "every value converts" rule calendaring relies on.
5. **Big integers.** Temper has none; a pure Temper one would be slow
   on every backend, for ranges no calendar needs.
6. **`Float64` seconds or Julian dates.** Inexact (see above); a
   conversion for science, not a core type.

## Recommendation

**Option 3.** One range for every type: years -999,999,999 to
999,999,999, and instants from -999999999-01-01T00:00:00Z to
999999999-12-31T23:59:59.999999999Z (seconds -31,557,014,135,683,200
to 31,556,889,832,780,799, a 292nd of `Int64`'s reach, so sums of two
in-range values never wrap). It's the widest range where:

- years, months, days, and every time field stay an `Int`, so text,
  fields, and comparisons cost nothing more than today;
- the calendar's arithmetic stays in `Int` but for one step. Hinnant's
  algorithms count 400-year eras, and ±999,999,999 years is ±2.5
  million eras, so era and day-of-era stay `Int`, and only
  `era * 146097 + dayOfEra` is `Int64`. Converting an instant to a
  date is already `Int64` division today;
- instants keep nanoseconds exactly, as java.time does at the same
  range;
- the representation could still widen later (option 4) without a
  format change.

Cost per backend: two or three more `Int64` operations per date to
instant conversion, nothing on parsing, formatting, or comparing
fields. That's noise in C++, C#, Java, Rust, and Lua 5.4; small in
Python and JS next to the work already done; and a few allocations in
Lua 5.1 and LuaJIT, which already allocate for every instant.

## Text

- **Years 0000 to 9999:** four digits, as now; year 0 becomes valid.
  RFC 3339 is exactly these years.
- **Other years:** ISO 8601's expanded form with a sign and at least
  six digits, as JS Temporal writes them (`+010000-01-01`,
  `-000001-12-31`), and up to nine (`-999999999-01-01`). Read the same:
  a sign and six to nine digits; `-000000` is an error, as in
  Temporal. java.time differs: it writes a sign only past four digits
  (`+10000`, `-0001`); whether to read that form too is a detail for
  the chunk.
- **Astronomical numbering:** year 0 is 1 BCE and -1 is 2 BCE, as
  ISO 8601, Temporal, and java.time count. The calendar stays the
  proleptic Gregorian: dates before 1582 are a count, not what people
  wrote then.
- **RFC 3339 users** (Celvet's CEL timestamps, protobuf) check years 0
  or 1 to 9999 themselves; a strict RFC 3339 option can come if
  callers want one.

## Scientific time

- **Now (with the range):** nothing more. Instants stay UTC without
  leap seconds (POSIX time, as Temporal and java.time), proleptic
  before 1972, which is what calendaring wants and what science
  converts from.
- **Phase 4:** the leap second table (1972 on, with its expiry) and
  TAI, TT (TAI + 32.184 s exactly), and GPS as types of their own
  (the plan's "separate what differs"), each the same `Int64` seconds
  and nanos on its own scale, so leap seconds (23:59:60) exist there.
  Julian and modified Julian dates exactly as a day number and
  nanoseconds, with `Float64` conversions for those who want them.
- **Left out:** UT1 and ΔT (need IERS data or models), TDB and TCB
  (need ephemeris series), the rubber seconds of 1961 to 1971 UTC,
  and non-Gregorian calendars, as the plan says.

## What changes in phase 1's API

- A `PlainDate` class (`year`, `month`, `day`, all `Int`), Temporal's
  name, replacing std's `Date` in `PlainDateTime.date`,
  `Clock.today`, `epochDay`, and `dateOfEpochDay`, with
  `PlainDate.fromDate(date)` and `toDate()` (which throws outside
  years 1 to 9999) for std interop. `compareDates` becomes
  `PlainDate.compare`, with `equals`.
- `epochDay` gives an `Int64`; `dateOfEpochDay` takes one.
- `minYear` and `maxYear` become ±999,999,999; the instant and
  duration bounds and their messages follow.
- Parsers and formatters gain expanded years.
- The plan's decisions 1 and 2 change; the "Toward std/temporal"
  section's split on range becomes real.

About one chunk: a new class with its tests, calendar and text changes,
and new conformance cases (Temporal's and java.time's expanded-year
examples).
