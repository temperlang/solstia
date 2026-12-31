# Vast time

How far Solstia's values reach, and what it costs. Built: years
-100,000,000,000 to +100,000,000,000 (decided with Tom, 2026-12-31).

The goal (see [the plan](plan.md#decisions)): time "much further into
the past or future", usable for modern calendaring and for science
"without having to jump hoops", and still efficient. Tom's bar: the
range must hold the history of the universe (13.8 billion years), and
nothing that exists in time should suddenly lose precision.

## What integers reach

Temper's `Int` is 32 bits, `Int64` 64, on every backend.

| Count | `Int` (32 bits) | `Int64` |
| --- | --- | --- |
| Years | ±2.1 billion | ±9.2 × 10¹⁸ |
| Days since 1970 | ±5.9 million years | ±25 quadrillion years |
| Seconds since 1970 | 1901 to 2038 | ±292.3 billion years |
| Milliseconds | ±25 days | ±292.3 million years |
| Nanoseconds | ±2.1 seconds | ±292 years (1677 to 2262) |

So `Int64` seconds with nanoseconds beside them, as instants already
are, hold ±292,277,024,626 years exactly to the nanosecond: 21 times
the universe's age. Years past ±2.1 billion need an `Int64` too, and
so do epoch days past ±5.9 million years.

A `Float64` holds whole seconds exactly only to ±285 million years,
and its fractions shrink with size, so it's no core type.

What others reach:

| Library | Range | Resolution |
| --- | --- | --- |
| Python `datetime`, C# `DateTime`, and std's `Date` | years 1 to 9999 | µs, 100 ns |
| RFC 3339 | years 0 to 9999 | any |
| protobuf `Timestamp`, CEL | years 1 to 9999 | ns |
| JS Temporal | years -271,821 to 275,760 | ns |
| Rust chrono | about ±262,000 years | ns |
| java.time `Instant`, `LocalDate` | years ±1,000,000,000 | ns, days |
| **Solstia** | **years ±100,000,000,000** | **ns** |

## The range

**Years -100,000,000,000 to +100,000,000,000** for every type, and
instants from -100000000000-01-01T00:00:00Z to
+100000000000-12-31T23:59:59.999999999Z, seconds
-3,155,695,262,167,219,200 to 3,155,695,137,864,403,199.

- **Int64, no big integers.** Int64 covers the universe's past seven
  times over and the far future to 100 billion years: the Sun's end
  (about 5 to 8 billion years on), the Milky Way's merger with
  Andromeda, and the Local Group's. A big integer type, which Temper
  lacks, would be slow on every backend for nothing that exists in
  time; what Int64 can't hold is cosmology's 10¹⁴-year star death or
  10¹⁰⁰-year heat death, where no calendar or nanosecond means much.
- **Why 100 billion, not 292.** Every difference of two instants is a
  `Duration` (`until` never fails), so the whole span, 200 billion
  years, must fit an `Int64` of seconds; that allows at most ±146
  billion, and 100 billion is the round number below it.
- **Nothing wraps or rounds.** Each value checks its range when made,
  sums that could pass `Int64`'s ends (instant plus duration, duration
  plus duration, durations read from text) are checked before adding,
  and errors name the range: `instant out of range: years
  -100000000000 to 100000000000`. Within it, every instant, date, and
  duration is exact to the nanosecond; tests round-trip text, offsets,
  and arithmetic at both ends and at points spread across the range.
- **The Gregorian calendar, proleptic.** It's a count of days before
  1582, and in deep time a label, not anything people wrote; but it's
  well defined at any year, so dates never become imprecise. The
  calendar drifts from the seasons over millions of years, and Earth's
  days lengthen; those are time scales' concerns (below), not the
  count's.

Past the range, a later big integer could extend it without a format
change: text already has no year limit but the 12 digits read, and
JSON is the text.

## Representation

- `Instant` and `Duration`: as before, `Int64` seconds and `Int`
  nanoseconds, with wider bounds.
- `PlainDate`, Solstia's own date (JS Temporal's name): `year` an
  `Int64`, `month` and `day` `Int`s, replacing std's `Date`, which
  can't hold years outside 1 to 9999 on Python or C#. `fromDate` and
  `toDate` convert; `toDate` throws outside years 1 to 9999 on every
  backend, so every language agrees.
- Epoch days are `Int64`s.
- Hinnant's algorithms run in `Int`s for years to about ±1 million;
  past those, whole 400-year eras (146,097 days each) come off first
  in `Int64`s, so the algorithm is exact over the range with no
  `Int64` division on the common path.

### Cost per backend

`Int64` is native in C++, C#, Java, Rust, and Lua 5.3 and up; a Python
`int` with wrapping helpers; a JS `bigint`; and in Lua 5.1 and LuaJIT
a table of two halves, so each operation allocates. Instants already
paid for `Int64` seconds; the range adds a few comparisons and
conversions per date. Parsing and formatting an instant and a date,
before and after, on the same machine (noisy; ranges of runs):

| Backend | Years 1 to 9999 | This range |
| --- | --- | --- |
| JavaScript (Node) | 3.3 to 3.4 µs | 2.4 to 2.5 µs |
| Python 3.12 | 64 to 69 µs | 68 to 74 µs |
| LuaJIT | 17 to 20 µs | 23 to 27 µs |
| Lua 5.1 | 350 to 370 µs | 390 to 420 µs |

JavaScript got faster, since std's `Date` cost more there than the
`Int64` checks; LuaJIT pays most, for its `Int64` tables (native
`int64_t` cdata in Temper's LuaJIT runtime would help every library).
C++, C#, Java, and Rust pay a few machine instructions.

## Text

- **Years 0000 to 9999:** four digits. RFC 3339 is exactly these years,
  and year 0 is valid.
- **Other years:** ISO 8601's expanded form, a sign and at least six
  digits, as JS Temporal writes them (`+010000-01-01`,
  `-000001-12-31`, `-13800000000-01-01`). Read: a sign and 6 to 12
  digits; in the basic form, the year is all the date's digits but
  the last four (`-0000440315`). A sign with years 0 to 9999 reads too
  (`+002026-12-31`), but `-000000` is an error, as in Temporal.
  java.time's `+10000` and `-0001` aren't read: one form, as strict as
  Temporal.
- **Astronomical numbering:** year 0 is 1 BCE and -1 is 2 BCE, as
  ISO 8601, Temporal, and java.time count.
- **RFC 3339 users** (Celvet's CEL timestamps, protobuf) check years 0
  or 1 to 9999 themselves; a strict RFC 3339 option can come if
  callers want one.

## Scientific time and leap seconds

- **Now:** instants are UTC without leap seconds (POSIX time, as
  Temporal and java.time), proleptic before 1972, which is what
  calendaring wants and what science converts from. Second 60 reads
  as 59.
- **Leap seconds, later (wanted, also for modern uses):** UTC with leap
  seconds as a time scale of its own, beside TAI, TT (TAI + 32.184 s
  exactly), and GPS (the plan's "separate what differs"): each the
  same `Int64` seconds and nanos, counted on its scale, so the shape
  and range don't change. A leap second table (1972 on, both signs,
  since a negative one may come, with the table's expiry) converts
  between scales; on the UTC scale 23:59:60 exists, so its text reads
  and writes second 60, and a minute may have 59, 60, or 61 seconds.
  Instants and civil types stay leap-free, so calendaring is
  unchanged. Planned for phase 4, or sooner if wanted.
- **Also later:** Julian and modified Julian dates exactly as a day
  number and nanoseconds, with `Float64` conversions for those who
  want them.
- **Left out:** UT1 and ΔT (need IERS data or models), TDB and TCB
  (need ephemeris series), the rubber seconds of 1961 to 1971 UTC,
  and non-Gregorian calendars, as the plan says.
