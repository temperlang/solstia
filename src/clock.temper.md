# Clocks

Where "now" comes from. Code that asks a `Clock` rather than the
system can be tested with a `FixedClock`, as java.time's `Clock`
allows.

    let { Date } = import("std/temporal");

    export interface Clock {
      /** The current instant. */
      public now(): Instant;

      /** The current date at `offset`. */
      public today(offset: UtcOffset): PlainDate throws SolstiaError {
        (try now().toOffsetDateTime(offset)).dateTime.date
      }
    }

A clock that always gives the same instant.

    export class FixedClock(public instant: Instant) extends Clock {
      public now(): Instant { instant }
    }

## The system clock

The host's wall clock, as UTC with no leap seconds: Python's
`time.time_ns`, JavaScript's `Date.now`, Java's `Instant.now`, C#'s
`DateTime.UtcNow`, Rust's `SystemTime::now`, C++'s
`std::chrono::system_clock`, and Lua's `os.time`. Its precision is
the host's, at most microseconds (Python, Java, C#, Rust, C++),
milliseconds in JavaScript, and whole seconds in Lua. It can go back
when the host's clock is set, so measure elapsed time with care.

    export let systemClock: Clock = new SystemClock();

    class SystemClock extends Clock {
      public now(): Instant {
        let micros = hostEpochMicros().toInt64() orelse panic();
        let seconds = floorDivide64(micros, 1_000_000i64);
        let rest = (micros - seconds * 1_000_000i64).toInt32() orelse panic();
        new Instant(seconds, rest * 1000) orelse panic()
      }
    }

Each backend's host code gives microseconds since the epoch, exact in
a `Float64` until the year 2255. Where there's none, as in Temper's
interpreter, the clock gives midnight UTC of std's `Date.today()`,
whose backends all connect it: the right day, at least.

    @connected(["cpp", "csharp", "java", "js", "lua", "py", "rust"])
    let hostEpochMicros(): Float64 {
      (epochDay(PlainDate.fromDate(Date.today())).toFloat64() orelse panic()) * 86_400_000_000.0
    }

## Tests

    test("fixed clocks") {
      let i = parseInstant("2026-12-30T23:30:00Z") orelse panic();
      let clock: Clock = new FixedClock(i);
      assert(Instant.compare(clock.now(), i) == 0);
      assert((clock.today(UtcOffset.utc) orelse panic()).toString() == "2026-12-30");
      assert((clock.today(UtcOffset.fromHours(1) orelse panic()) orelse panic()).toString() == "2026-12-31");
      assert((clock.today(UtcOffset.fromHours(-24 + 1) orelse panic()) orelse panic()).toString() == "2026-12-30");
      assert((clock.today(UtcOffset.utc) orelse panic()).equals(new PlainDate(2026i64, 12, 30) orelse panic()));
      let last = new FixedClock(parseInstant("+100000000000-12-31T23:59:59Z") orelse panic());
      assert((last.today(UtcOffset.utc) orelse panic()).toString() == "+100000000000-12-31");
      assert((do { last.today(UtcOffset.fromHours(1) orelse panic()); "ok" } catch (e) { e.message }) == "date out of range: years -100000000000 to 100000000000");
    }

The system clock is past the day this was written, and before the
year 2200; it never goes back between two calls here (on a host whose
clock is set back between them, this could fail).

    test("the system clock") {
      let start = parseInstant("2026-12-30T00:00:00Z") orelse panic();
      let end = parseInstant("2200-01-01T00:00:00Z") orelse panic();
      let a = systemClock.now();
      let b = systemClock.now();
      assert(Instant.compare(a, start) >= 0 && Instant.compare(a, end) < 0) { a.toString() };
      assert(Instant.compare(a, b) <= 0) { "${a.toString()} ${b.toString()}" };
      let today = systemClock.today(UtcOffset.utc) orelse panic();
      assert(today.year >= 2026i64 && today.year < 2200i64);
    }
