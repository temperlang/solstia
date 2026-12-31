# Solstia

Time values and their text, the same in every language. Solstia reads
and writes RFC 3339 and ISO 8601 exactly, to the nanosecond, in C++,
C#, Java, JavaScript, Lua, Python, and Rust: one parser, so a
timestamp a Python service accepts is one a Lua gateway and a browser
accept too, with the same instant, the same errors, and the same text
back. It's pure Temper, but for one clock call per language.

**Status: early; phase 1 of [the plan](docs/plan.md) is done.** What
works now, over years -100 billion to +100 billion (seven times the
universe's age either way): instants, exact durations, UTC offsets, plain dates, times,
and date-times, offset date-times, RFC 3339 and ISO 8601 text (extended
and basic, fractions, offsets, leap seconds), JSON, and clocks,
including a fixed one for tests. Time zones come next. Solstia stays
beta until Temper's translations reach 1.0, and the API will change.

Solstia is also a proving ground for Temper's std/temporal: its value
types are shaped so std can adopt them with little change, though the
two may part ways on range, host types, and zone data (see
[the plan](docs/plan.md#toward-stdtemporal)).

## Example

In Temper, in a function that `throws SolstiaError`:

```temper
// RFC 3339 text: an instant, or the date-time and offset it was written at.
let i = try parseInstant("1996-12-19T16:39:57-08:00");
i.toString();   // "1996-12-20T00:39:57Z"
i.seconds;      // 851042397, since 1970 began in UTC
let seen = try parseOffsetDateTime("1996-12-19T16:39:57-08:00");
seen.toString();               // "1996-12-19T16:39:57-08:00", offset kept
seen.dateTime.date.toString(); // "1996-12-19", a PlainDate

// ISO 8601's basic form, and a fixed number of digits.
formatInstant(i, { basic: true, digits: 3 });   // "19961220T003957.000Z"

// Exact arithmetic, to the nanosecond.
let later = try i.plus(try parseDuration("PT1H30M0.5S"));
later.toString();             // "1996-12-20T02:09:57.5Z"
i.until(later).toString();    // "PT1H30M0.5S"
later.equals(i);              // false, as Instant.compare says

// Leap seconds read as :59, and errors say where.
(try parseInstant("1990-12-31T23:59:60Z")).toString();  // "1990-12-31T23:59:59Z"
parseInstant("1985-02-29T00:00:00Z");
// throws "day out of range for 1985-02: 01 to 28 at 8"

// Years past 9999 and before 0, exact to the nanosecond.
(try parseInstant("-13800000000-01-01T00:00:00.000000001Z")).seconds;
// -435485999767219200
(try new PlainDate(-44i64, 3, 15)).toString();   // "-000044-03-15", 44 BCE

// A clock you can fix in tests, and the system's.
let clock: Clock = new FixedClock(i);
clock.today(try UtcOffset.fromHours(-8));   // 1996-12-19
systemClock.now();
```

## What it reads

Years 0000 to 9999, and ±100 billion years in ISO 8601's expanded
form (`+010000-01-01`, `-13800000000-01-01`); dates `1985-04-12` or
`19850412`; times with or
without seconds, with a fraction of up to nine digits after `.` or
`,`; `T`, `t`, or a space between; `Z`, `z`, or offsets such as
`-08:00`, `+0530`, `+05`, and `+00:19:32`; and durations such as
`PT1H30M` and `-PT0.5S`. Each value's text is all of it, nothing
more, and a date's form (extended or basic) is its time's and offset's
too. The details are in [text](src/text.temper.md#whats-read).

## Tests

Tests sit beside the code in each `src/*.temper.md` file: RFC 3339's
examples (section 5.8), ISO 8601's forms of the same values, epoch
seconds and days checked against Python's `datetime`, round trips
through every form, every error's message and position, arithmetic at
both ends of the range, and JSON.

## Development

Written with Claude Code and Opus 5.5.

Run tests with [Temper](https://temperlang.dev/), on the interpreter
while working:

    temper test

Or on every backend:

    temper test -b cpp -b csharp -b java -b js -b lua -b py -b rust

Source files in `src/` are literate Markdown: `calendar.temper.md` has
the Gregorian calendar, `PlainDate`, and epoch days, `values.temper.md` the value
types, `text.temper.md` parsing and formatting, and `clock.temper.md`
clocks. The system clock's host code, one small function per
language, is beside them (`__connected__.py`, `_connected.js`,
`SolstiaConnected.java`, and so on).

CI ([test.yml](.github/workflows/test.yml)) runs the tests on every
backend, and on Lua 5.1 and LuaJIT, with Temper's compiler built from
a pinned commit.

## License

Apache-2.0 OR MIT, at your option; see [COPYRIGHT](COPYRIGHT) and
[NOTICE](NOTICE).
