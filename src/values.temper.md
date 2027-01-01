# Values

Solstia's value types: an `Instant` on the UTC timeline, an exact
`Duration`, a `UtcOffset`, and the civil types, `PlainTime`,
`PlainDateTime`, and `OffsetDateTime`, with the
[calendar](calendar.temper.md)'s `PlainDate`. They're shaped as std/temporal might own them later (see
[the plan](../docs/plan.md#toward-stdtemporal)): immutable, public
fields only, names as JS Temporal and java.time use them, and JSON as
their ISO 8601 text, so a move to std keeps stored data.

Each type checks its fields when made, so a value that exists is
valid. Text and JSON are in [text](text.temper.md).

    let {
      InterchangeContext,
      JsonError,
      JsonProducer,
      JsonShapeError,
      JsonString,
      JsonSyntaxTree,
    } = import("std/json");

## Errors

Solstia's errors share one root. Values out of range or with bad
fields are an `InvalidTimeValue`; text that isn't what a parser reads
is an `InvalidTimeText`, with the position, in code points, where it
went wrong.

    export sealed interface SolstiaError extends Error {}

    export class InvalidTimeValue(public message: String) extends SolstiaError {
      public toString(): String { message }
    }

    export class InvalidTimeText(public message: String, public position: Int) extends SolstiaError {
      public toString(): String { message }
    }

    let nanosPerSecond = 1_000_000_000;
    let nanosPerSecond64 = 1_000_000_000i64;
    let secondsPerDay = 86400;
    let secondsPerDay64 = 86400i64;

The instant range is the calendar's years:
-100000000000-01-01T00:00:00Z to
+100000000000-12-31T23:59:59.999999999Z, about a third of what
`Int64` seconds reach. A duration spans at most the whole range, so
the difference of any two instants is one, and that span still fits
an `Int64`; sums that could pass it are checked before they're made,
so nothing wraps.

    let minInstantSeconds = -3_155_695_262_167_219_200i64;
    let maxInstantSeconds = 3_155_695_137_864_403_199i64;
    let maxDurationSeconds = 6_311_390_400_031_622_399i64;

    let instantRange(): InvalidTimeValue { new InvalidTimeValue("instant out of range: years -100000000000 to 100000000000") }
    let durationRange(): InvalidTimeValue { new InvalidTimeValue("duration out of range: the span of years -100000000000 to 100000000000") }

## Instant

A point on the UTC timeline: whole `seconds` since
1970-01-01T00:00:00Z, toward minus infinity, and `nanos` from 0 to
999,999,999 past them, as protobuf's `Timestamp` and POSIX time count,
with no leap seconds. Text is RFC 3339 in UTC:
`2009-02-13T23:31:30.5Z`; outside years 0 to 9999, which RFC 3339
can't write, ISO 8601's expanded years: `-13800000000-01-01T00:00:00Z`.

    @json
    export class Instant {
      public seconds: Int64;
      public nanos: Int;

      /** Throws an `InvalidTimeValue` outside the range, or for nanos outside 0 to 999,999,999. */
      public constructor(seconds: Int64, nanos: Int = 0): Void throws SolstiaError {
        if (nanos < 0 || nanos >= nanosPerSecond) {
          throw new InvalidTimeValue("nanos out of range: 0 to 999999999");
        }
        if (seconds < minInstantSeconds || seconds > maxInstantSeconds) { throw instantRange(); }
        this.seconds = seconds;
        this.nanos = nanos;
      }

      /**
       * Milliseconds since the epoch, as JavaScript's `Date` and Java's
       * `currentTimeMillis` count: any `Int64` of them, about 292 million
       * years either way, is an instant.
       */
      public static fromEpochMilliseconds(milliseconds: Int64): Instant {
        let s = floorDivide64(milliseconds, 1000i64);
        let ms = (milliseconds - s * 1000i64).toInt32() orelse panic();
        new Instant(s, ms * 1_000_000) orelse panic()
      }

      /**
       * Whole milliseconds since the epoch, toward minus infinity: throws
       * an `InvalidTimeValue` past an `Int64` of them.
       */
      public toEpochMilliseconds(): Int64 throws SolstiaError {
        let ms = nanos / 1_000_000;
        // Int64's ends are 9223372036854775.807 s and -9223372036854776 s + 0.192.
        let top = 9_223_372_036_854_775i64;
        let bottom = -9_223_372_036_854_776i64;
        if (seconds > top || seconds == top && ms > 807 || seconds < bottom || seconds == bottom && ms < 192) {
          throw new InvalidTimeValue("instant out of range for epoch milliseconds: about 292 million years either way");
        }
        // Below 0, a second up first, so the product can't pass Int64's end.
        if (seconds < 0i64) {
          (seconds + 1i64) * 1000i64 + (ms - 1000).toInt64()
        } else {
          seconds * 1000i64 + ms.toInt64()
        }
      }

      public plus(duration: Duration): Instant throws SolstiaError {
        // The duration's seconds toward minus infinity, and nanos from 0 up.
        let negative = duration.nanos < 0;
        let ds = duration.seconds - (if (negative) { 1i64 } else { 0i64 });
        // Checked before adding, which could pass Int64's ends; a carry
        // from the nanos may still bring a second below the range back.
        if (ds > maxInstantSeconds - seconds || ds < minInstantSeconds - seconds - 1i64) { throw instantRange(); }
        var s = seconds + ds;
        var n = nanos + duration.nanos + (if (negative) { nanosPerSecond } else { 0 });
        if (n >= nanosPerSecond) {
          s += 1i64;
          n -= nanosPerSecond;
        }
        try new Instant(s, n)
      }

      public minus(duration: Duration): Instant throws SolstiaError { try plus(duration.negated()) }

      /** The duration from this instant to `other`: negative if `other` is earlier. */
      public until(other: Instant): Duration {
        durationOf(other.seconds - seconds, other.nanos - nanos) orelse panic()
      }

      /** The date and time at `offset`: throws outside the years there. */
      public toOffsetDateTime(offset: UtcOffset): OffsetDateTime throws SolstiaError {
        let local = seconds + offset.seconds.toInt64();
        let days = floorDivide64(local, secondsPerDay64);
        let secondOfDay = (local - days * secondsPerDay64).toInt32() orelse panic();
        let date = try dateOfEpochDay(days);
        let time = new PlainTime(secondOfDay / 3600, secondOfDay / 60 % 60, secondOfDay % 60, nanos) orelse panic();
        new OffsetDateTime(new PlainDateTime(date, time), offset)
      }

      /** The date-time and offset in `zone`: throws outside the years there. */
      public toZonedDateTime(zone: TimeZone): ZonedDateTime throws SolstiaError { try new ZonedDateTime(this, zone) }

      /** -1, 0, or 1 as `a` is before, the same as, or after `b`. */
      public static compare(a: Instant, b: Instant): Int { compareParts(a.seconds, a.nanos, b.seconds, b.nanos) }

      /** The same point: `compare(this, other) == 0`. */
      public equals(other: Instant): Boolean { seconds == other.seconds && nanos == other.nanos }

      public toString(): String { instantText(seconds, nanos, defaultOptions) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): Instant throws JsonError {
        if (t is JsonString) {
          parseInstant(t.content) orelse throw new JsonShapeError("expected Instant")
        } else {
          throw new JsonShapeError("expected Instant")
        }
      }
    }

A duration from seconds and nanos within ±999,999,999 of any signs,
given one sign.

    let durationOf(seconds: Int64, nanos: Int): Duration throws SolstiaError {
      var s = seconds;
      var n = nanos;
      if (n >= nanosPerSecond) {
        s += 1i64;
        n -= nanosPerSecond;
      } else if (n <= -nanosPerSecond) {
        s -= 1i64;
        n += nanosPerSecond;
      }
      if (s > 0i64 && n < 0) {
        s -= 1i64;
        n += nanosPerSecond;
      } else if (s < 0i64 && n > 0) {
        s += 1i64;
        n -= nanosPerSecond;
      }
      try new Duration(s, n)
    }

    let compareParts(s1: Int64, n1: Int, s2: Int64, n2: Int): Int {
      if (s1 != s2) { return if (s1 < s2) { -1 } else { 1 }; }
      if (n1 < n2) { -1 } else if (n1 > n2) { 1 } else { 0 }
    }

## Duration

Exact elapsed time: `seconds` and `nanos`, both with the duration's
sign (-1.5 s is -1 s and -500,000,000 ns), as protobuf's `Duration`.
Days, months, and years aren't durations (a day may have 23 or 25
hours somewhere): they're periods, a later phase. Text is ISO 8601's,
in hours, minutes, and seconds, as java.time writes it, with a leading
sign as ISO 8601-2 and JS Temporal do: `PT1H30M`, `-PT0.5S`, `PT0S`.

    @json
    export class Duration {
      public seconds: Int64;
      public nanos: Int;

      /**
       * Throws an `InvalidTimeValue` if the parts' signs differ, nanos
       * are outside ±999,999,999, or it's longer than the instant range.
       */
      public constructor(seconds: Int64, nanos: Int = 0): Void throws SolstiaError {
        if (nanos <= -nanosPerSecond || nanos >= nanosPerSecond) {
          throw new InvalidTimeValue("nanos out of range: -999999999 to 999999999");
        }
        if (seconds > 0i64 && nanos < 0 || seconds < 0i64 && nanos > 0) {
          throw new InvalidTimeValue("duration parts must share a sign");
        }
        if (seconds > maxDurationSeconds || seconds < -maxDurationSeconds) { throw durationRange(); }
        this.seconds = seconds;
        this.nanos = nanos;
      }

      /** Any `Int64` of milliseconds, about 292 million years either way, is a duration. */
      public static ofMilliseconds(milliseconds: Int64): Duration {
        let s = milliseconds / 1000i64 orelse panic();
        let ms = (milliseconds % 1000i64 orelse panic()).toInt32() orelse panic();
        new Duration(s, ms * 1_000_000) orelse panic()
      }

      /** Any `Int64` of nanoseconds, about 292 years either way, is a duration. */
      public static ofNanoseconds(nanoseconds: Int64): Duration {
        let s = nanoseconds / nanosPerSecond64 orelse panic();
        let n = (nanoseconds % nanosPerSecond64 orelse panic()).toInt32() orelse panic();
        new Duration(s, n) orelse panic()
      }

      /** -1, 0, or 1. */
      public get sign(): Int {
        if (seconds > 0i64 || nanos > 0) { 1 } else if (seconds < 0i64 || nanos < 0) { -1 } else { 0 }
      }

      public negated(): Duration { new Duration(-seconds, -nanos) orelse panic() }

      public plus(other: Duration): Duration throws SolstiaError {
        // Checked before adding, which could pass Int64's ends.
        let o = other.seconds;
        if (o > 0i64 && seconds > maxDurationSeconds - o || o < 0i64 && seconds < -maxDurationSeconds - o) {
          throw durationRange();
        }
        try durationOf(seconds + o, nanos + other.nanos)
      }

      public minus(other: Duration): Duration throws SolstiaError { try plus(other.negated()) }

      public static compare(a: Duration, b: Duration): Int { compareParts(a.seconds, a.nanos, b.seconds, b.nanos) }

      /** The same length: `compare(this, other) == 0`. */
      public equals(other: Duration): Boolean { seconds == other.seconds && nanos == other.nanos }

      public toString(): String { durationText(seconds, nanos) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): Duration throws JsonError {
        if (t is JsonString) {
          parseDuration(t.content) orelse throw new JsonShapeError("expected Duration")
        } else {
          throw new JsonShapeError("expected Duration")
        }
      }
    }

## UtcOffset

A fixed offset from UTC, in `seconds` east, less than a day either way.
Text is `+05:30`, or `+00:19:32` with seconds (the time zone
database has such offsets before 1972), and `+00:00` for UTC.

    @json
    export class UtcOffset {
      public seconds: Int;

      /** Throws an `InvalidTimeValue` past ±23:59:59. */
      public constructor(seconds: Int): Void throws SolstiaError {
        if (seconds < -maxOffsetSeconds || seconds > maxOffsetSeconds) {
          throw new InvalidTimeValue("offset out of range: -23:59:59 to +23:59:59");
        }
        this.seconds = seconds;
      }

      public static let utc: UtcOffset = new UtcOffset(0) orelse panic();

      /** Hours and minutes east, both with the same sign: `UtcOffset.fromHours(-3, -30)` is -03:30. */
      public static fromHours(hours: Int, minutes: Int = 0): UtcOffset throws SolstiaError {
        if (minutes < -59 || minutes > 59) { throw new InvalidTimeValue("offset minutes out of range: -59 to 59"); }
        if (hours > 0 && minutes < 0 || hours < 0 && minutes > 0) {
          throw new InvalidTimeValue("offset hours and minutes must share a sign");
        }
        try new UtcOffset(hours * 3600 + minutes * 60)
      }

      public static compare(a: UtcOffset, b: UtcOffset): Int { compareInts(a.seconds, b.seconds) }

      public equals(other: UtcOffset): Boolean { seconds == other.seconds }

      public toString(): String { offsetText(seconds, false) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): UtcOffset throws JsonError {
        if (t is JsonString) {
          parseUtcOffset(t.content) orelse throw new JsonShapeError("expected UtcOffset")
        } else {
          throw new JsonShapeError("expected UtcOffset")
        }
      }
    }

    let maxOffsetSeconds = 86399;

    let compareInts(a: Int, b: Int): Int { if (a < b) { -1 } else if (a > b) { 1 } else { 0 } }

## PlainTime

A time of day with no date or offset: `hour` 0 to 23, `minute` and
`second` 0 to 59, and `nanosecond` 0 to 999,999,999. Text is
`09:30:00`, with a fraction as needed.

    @json
    export class PlainTime {
      public hour: Int;
      public minute: Int;
      public second: Int;
      public nanosecond: Int;

      /** Throws an `InvalidTimeValue` for a field out of range. */
      public constructor(hour: Int, minute: Int, second: Int = 0, nanosecond: Int = 0): Void throws SolstiaError {
        if (hour < 0 || hour > 23) { throw new InvalidTimeValue("hour out of range: 0 to 23"); }
        if (minute < 0 || minute > 59) { throw new InvalidTimeValue("minute out of range: 0 to 59"); }
        if (second < 0 || second > 59) { throw new InvalidTimeValue("second out of range: 0 to 59"); }
        if (nanosecond < 0 || nanosecond >= nanosPerSecond) {
          throw new InvalidTimeValue("nanosecond out of range: 0 to 999999999");
        }
        this.hour = hour;
        this.minute = minute;
        this.second = second;
        this.nanosecond = nanosecond;
      }

      public static let midnight: PlainTime = new PlainTime(0, 0) orelse panic();

      /** Nanoseconds since midnight. */
      public get nanosecondOfDay(): Int64 {
        secondOfDay(this).toInt64() * nanosPerSecond64 + nanosecond.toInt64()
      }

      /** Throws an `InvalidTimeValue` outside 0 to a day less 1 ns. */
      public static fromNanosecondOfDay(nanoseconds: Int64): PlainTime throws SolstiaError {
        if (nanoseconds < 0i64 || nanoseconds >= secondsPerDay64 * nanosPerSecond64) {
          throw new InvalidTimeValue("nanosecond of day out of range: 0 to 86399999999999");
        }
        let s = (nanoseconds / nanosPerSecond64 orelse panic()).toInt32() orelse panic();
        let n = (nanoseconds % nanosPerSecond64 orelse panic()).toInt32() orelse panic();
        new PlainTime(s / 3600, s / 60 % 60, s % 60, n) orelse panic()
      }

      public static compare(a: PlainTime, b: PlainTime): Int {
        compareParts(secondOfDay(a).toInt64(), a.nanosecond, secondOfDay(b).toInt64(), b.nanosecond)
      }

      public equals(other: PlainTime): Boolean {
        hour == other.hour && minute == other.minute && second == other.second && nanosecond == other.nanosecond
      }

      public toString(): String { plainTimeText(hour, minute, second, nanosecond, defaultOptions) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): PlainTime throws JsonError {
        if (t is JsonString) {
          parsePlainTime(t.content) orelse throw new JsonShapeError("expected PlainTime")
        } else {
          throw new JsonShapeError("expected PlainTime")
        }
      }
    }

    let secondOfDay(t: PlainTime): Int { t.hour * 3600 + t.minute * 60 + t.second }

## PlainDateTime

A date and a time of day with no offset or zone, as a wall clock
shows it: `2026-12-30T09:30:00`.

    @json
    export class PlainDateTime {
      public date: PlainDate;
      public time: PlainTime;

      public constructor(date: PlainDate, time: PlainTime = PlainTime.midnight): Void {
        this.date = date;
        this.time = time;
      }

      /** From its fields, with an `Int` year as `PlainDate.ymd`; throws an `InvalidTimeValue` for a field out of range. */
      public static ymdHms(
        year: Int, month: Int, day: Int, hour: Int, minute: Int, second: Int = 0, nanosecond: Int = 0,
      ): PlainDateTime throws SolstiaError {
        let date = try new PlainDate(year.toInt64(), month, day);
        new PlainDateTime(date, try new PlainTime(hour, minute, second, nanosecond))
      }

      /** As `PlainDate`'s, at the same time. */
      public plusDays(days: Int): PlainDateTime throws SolstiaError { new PlainDateTime(try date.plusDays(days), time) }
      public plusMonths(months: Int): PlainDateTime throws SolstiaError { new PlainDateTime(try date.plusMonths(months), time) }
      public plusYears(years: Int): PlainDateTime throws SolstiaError { new PlainDateTime(try date.plusYears(years), time) }

      /** The date-time at `offset`, a moment on the timeline. */
      public atOffset(offset: UtcOffset): OffsetDateTime { new OffsetDateTime(this, offset) }

      /** The date-time in `zone`, as `disambiguation` says for gaps and overlaps. */
      public atZone(zone: TimeZone, disambiguation: Disambiguation = Disambiguation.compatible): ZonedDateTime throws SolstiaError {
        try new ZonedDateTime(try zone.instantOf(this, disambiguation), zone)
      }

      public static compare(a: PlainDateTime, b: PlainDateTime): Int {
        let dates = PlainDate.compare(a.date, b.date);
        if (dates != 0) { dates } else { PlainTime.compare(a.time, b.time) }
      }

      public equals(other: PlainDateTime): Boolean { date.equals(other.date) && time.equals(other.time) }

      public toString(): String { plainDateTimeText(date, time, defaultOptions) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): PlainDateTime throws JsonError {
        if (t is JsonString) {
          parsePlainDateTime(t.content) orelse throw new JsonShapeError("expected PlainDateTime")
        } else {
          throw new JsonShapeError("expected PlainDateTime")
        }
      }
    }

## OffsetDateTime

A date-time and its offset from UTC, as RFC 3339 writes a moment:
`1996-12-19T16:39:57-08:00`. It keeps the offset that a parsed
`Instant` drops. Its instant may fall just outside the instant range
(+100000000000-12-31T23:00:00-05:00), which `toInstant` reports.

    @json
    export class OffsetDateTime(
      public dateTime: PlainDateTime,
      public offset: UtcOffset,
    ) {
      /** Throws an `InvalidTimeValue` outside the instant range. */
      public toInstant(): Instant throws SolstiaError {
        try new Instant(epochSecondsOf(this), dateTime.time.nanosecond)
      }

      /** By instant, then by date-time, as java.time orders them. */
      public static compare(a: OffsetDateTime, b: OffsetDateTime): Int {
        let instants = compareParts(epochSecondsOf(a), a.dateTime.time.nanosecond, epochSecondsOf(b), b.dateTime.time.nanosecond);
        if (instants != 0) { instants } else { PlainDateTime.compare(a.dateTime, b.dateTime) }
      }

      /** The same date-time and offset, as `compare` gives 0: the same instant at another offset isn't equal. */
      public equals(other: OffsetDateTime): Boolean { dateTime.equals(other.dateTime) && offset.equals(other.offset) }

      public toString(): String { offsetDateTimeText(dateTime, offset, defaultOptions) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): OffsetDateTime throws JsonError {
        if (t is JsonString) {
          parseOffsetDateTime(t.content) orelse throw new JsonShapeError("expected OffsetDateTime")
        } else {
          throw new JsonShapeError("expected OffsetDateTime")
        }
      }
    }

Seconds since the epoch, within an `Int64` for every offset
date-time, if not always an instant's range.

    let epochSecondsOf(value: OffsetDateTime): Int64 {
      let d = value.dateTime;
      epochDay(d.date) * secondsPerDay64 + secondOfDay(d.time).toInt64() - value.offset.seconds.toInt64()
    }

## Tests

Instants hold seconds and nanos from 0 up, within the range; epoch
milliseconds count toward minus infinity.

    let instant(seconds: Int64, nanos: Int = 0): Instant { new Instant(seconds, nanos) orelse panic() }
    let duration(seconds: Int64, nanos: Int = 0): Duration { new Duration(seconds, nanos) orelse panic() }
    let parts(i: Instant): String { "${i.seconds.toString()} ${i.nanos.toString()}" }
    let dateTime(d: PlainDate, hour: Int = 0, minute: Int = 0, second: Int = 0, nanosecond: Int = 0): PlainDateTime {
      new PlainDateTime(d, new PlainTime(hour, minute, second, nanosecond) orelse panic())
    }
    let durationParts(d: Duration): String { "${d.seconds.toString()} ${d.nanos.toString()}" }

A test's attempt at something that may fail, and what it failed with.

    @fun interface Attempt(): Void throws SolstiaError;

    let message(f: Attempt): String {
      do { f(); "ok" } catch (e) { e.message }
    }

    test("instants") {
      let i = instant(1234567890i64, 5);
      assert(i.seconds == 1234567890i64 && i.nanos == 5);
      assert(instant(-1i64).toString() == "1969-12-31T23:59:59Z");
      assert(message { try new Instant(0i64, -1) } == "nanos out of range: 0 to 999999999");
      assert(message { try new Instant(0i64, 1_000_000_000) } == "nanos out of range: 0 to 999999999");
      assert(message { try new Instant(3_155_695_137_864_403_200i64) } == "instant out of range: years -100000000000 to 100000000000");
      assert(message { try new Instant(-3_155_695_262_167_219_201i64) } == "instant out of range: years -100000000000 to 100000000000");
      assert(message { try new Instant(9_223_372_036_854_775_807i64) } == "instant out of range: years -100000000000 to 100000000000");
      assert(instant(3_155_695_137_864_403_199i64, 999_999_999).toString() == "+100000000000-12-31T23:59:59.999999999Z");
      assert(instant(-3_155_695_262_167_219_200i64).toString() == "-100000000000-01-01T00:00:00Z");
      assert(instant(253402300799i64, 999_999_999).toString() == "9999-12-31T23:59:59.999999999Z");
      assert(instant(253402300800i64).toString() == "+010000-01-01T00:00:00Z");
      assert(instant(-62167219200i64).toString() == "0000-01-01T00:00:00Z");
      assert(instant(-62167219201i64).toString() == "-000001-12-31T23:59:59Z");
      assert(parts(Instant.fromEpochMilliseconds(1500i64)) == "1 500000000");
      assert(parts(Instant.fromEpochMilliseconds(-1i64)) == "-1 999000000");
      assert(parts(Instant.fromEpochMilliseconds(9_223_372_036_854_775_807i64)) == "9223372036854775 807000000");
      assert(parts(Instant.fromEpochMilliseconds(-9_223_372_036_854_775_807i64 - 1i64)) == "-9223372036854776 192000000");
      assert((instant(-1i64, 999_000_001).toEpochMilliseconds() orelse panic()) == -1i64);
      assert((instant(-1i64, 999_999_999).toEpochMilliseconds() orelse panic()) == -1i64);
      assert((instant(1i64, 999_999_999).toEpochMilliseconds() orelse panic()) == 1999i64);
      assert((instant(9223372036854775i64, 807_999_999).toEpochMilliseconds() orelse panic()) == 9_223_372_036_854_775_807i64);
      assert((instant(-9223372036854776i64, 192_000_000).toEpochMilliseconds() orelse panic()) == -9_223_372_036_854_775_807i64 - 1i64);
      let milliseconds = "instant out of range for epoch milliseconds: about 292 million years either way";
      assert(message { try instant(9223372036854775i64, 808_000_000).toEpochMilliseconds() } == milliseconds);
      assert(message { try instant(-9223372036854776i64, 191_999_999).toEpochMilliseconds() } == milliseconds);
      assert(message { try instant(3_155_695_137_864_403_199i64).toEpochMilliseconds() } == milliseconds);
      assert(Instant.compare(instant(0i64, 1), instant(0i64)) == 1);
      assert(Instant.compare(instant(-1i64, 999_999_999), instant(0i64)) == -1);
      assert(Instant.compare(instant(7i64, 7), instant(7i64, 7)) == 0);
    }

Adding a duration carries nanos either way; past the range is an
error, and so is a duration that reaches past it.

    test("instant arithmetic") {
      assert(parts(instant(0i64, 600_000_000).plus(duration(1i64, 500_000_000)) orelse panic()) == "2 100000000");
      assert(parts(instant(0i64).plus(duration(-1i64, -500_000_000)) orelse panic()) == "-2 500000000");
      assert(parts(instant(0i64).minus(duration(0i64, 1)) orelse panic()) == "-1 999999999");
      assert(parts(instant(5i64, 100).minus(duration(-1i64, -900)) orelse panic()) == "6 1000");
      assert(durationParts(instant(0i64).until(instant(1i64, 250_000_000))) == "1 250000000");
      assert(durationParts(instant(1i64, 250_000_000).until(instant(0i64))) == "-1 -250000000");
      assert(durationParts(instant(0i64, 900_000_000).until(instant(1i64, 100_000_000))) == "0 200000000");
      assert(durationParts(instant(1i64, 100_000_000).until(instant(0i64, 900_000_000))) == "0 -200000000");
      let first = instant(-3_155_695_262_167_219_200i64);
      let last = instant(3_155_695_137_864_403_199i64, 999_999_999);
      let span = first.until(last);
      assert(durationParts(span) == "6311390400031622399 999999999");
      assert(parts(first.plus(span) orelse panic()) == parts(last));
      assert(parts(last.minus(span) orelse panic()) == parts(first));
      assert(durationParts(last.until(first)) == "-6311390400031622399 -999999999");
      assert(message { try last.plus(duration(0i64, 1)) } == "instant out of range: years -100000000000 to 100000000000");
      assert(message { try first.minus(duration(0i64, 1)) } == "instant out of range: years -100000000000 to 100000000000");
      // Past Int64 if added as is: a range error, not a wrap.
      assert(message { try last.plus(span) } == "instant out of range: years -100000000000 to 100000000000");
      assert(message { try first.minus(span) } == "instant out of range: years -100000000000 to 100000000000");
      assert(message { try first.plus(span.negated()) } == "instant out of range: years -100000000000 to 100000000000");
    }

Durations keep one sign; past the instant range's span is an error.

    test("durations") {
      assert(durationParts(Duration.ofMilliseconds(-1500i64)) == "-1 -500000000");
      assert(durationParts(Duration.ofMilliseconds(2001i64)) == "2 1000000");
      assert(durationParts(Duration.ofMilliseconds(-9_223_372_036_854_775_807i64 - 1i64)) == "-9223372036854775 -808000000");
      assert(durationParts(Duration.ofNanoseconds(-1i64)) == "0 -1");
      assert(durationParts(Duration.ofNanoseconds(9_223_372_036_854_775_807i64)) == "9223372036 854775807");
      assert(durationParts(Duration.ofNanoseconds(-9_223_372_036_854_775_807i64 - 1i64)) == "-9223372036 -854775808");
      assert(message { try new Duration(1i64, -1) } == "duration parts must share a sign");
      assert(message { try new Duration(-1i64, 1) } == "duration parts must share a sign");
      assert(message { try new Duration(0i64, 1_000_000_000) } == "nanos out of range: -999999999 to 999999999");
      assert(durationParts(duration(6_311_390_400_031_622_399i64, 999_999_999)) == "6311390400031622399 999999999");
      assert(durationParts(duration(-6_311_390_400_031_622_399i64, -999_999_999)) == "-6311390400031622399 -999999999");
      assert(message { try new Duration(6_311_390_400_031_622_400i64) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(message { try new Duration(-6_311_390_400_031_622_400i64) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(message { try new Duration(-9_223_372_036_854_775_807i64 - 1i64) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(duration(0i64).sign == 0 && duration(0i64, -1).sign == -1 && duration(3i64).sign == 1);
      assert(durationParts(duration(1i64, 500_000_000).negated()) == "-1 -500000000");
      assert(durationParts(duration(1i64, 500_000_000).plus(duration(-2i64)) orelse panic()) == "0 -500000000");
      assert(durationParts(duration(1i64).minus(duration(1i64, 1)) orelse panic()) == "0 -1");
      assert(durationParts(duration(-1i64, -600_000_000).plus(duration(-1i64, -600_000_000)) orelse panic()) == "-3 -200000000");
      let longest = duration(6_311_390_400_031_622_399i64, 999_999_999);
      assert(message { try longest.plus(duration(0i64, 1)) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(message { try longest.negated().minus(duration(0i64, 1)) } == "duration out of range: the span of years -100000000000 to 100000000000");
      // Past Int64 if added as is: a range error, not a wrap.
      assert(message { try longest.plus(longest) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(message { try longest.negated().minus(longest) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(message { try longest.minus(longest.negated()) } == "duration out of range: the span of years -100000000000 to 100000000000");
      assert(Duration.compare(duration(0i64, -1), duration(0i64)) == -1);
      assert(Duration.compare(duration(-1i64), duration(0i64, -999_999_999)) == -1);
      assert(Duration.compare(duration(60i64), duration(59i64, 999_999_999)) == 1);
    }

Offsets are less than a day either way.

    test("offsets") {
      assert((UtcOffset.fromHours(5, 30) orelse panic()).seconds == 19800);
      assert((UtcOffset.fromHours(-3, -30) orelse panic()).seconds == -12600);
      assert(UtcOffset.utc.seconds == 0);
      assert((new UtcOffset(86399) orelse panic()).seconds == 86399);
      assert(message { try new UtcOffset(86400) } == "offset out of range: -23:59:59 to +23:59:59");
      assert(message { try new UtcOffset(-86400) } == "offset out of range: -23:59:59 to +23:59:59");
      assert(message { try UtcOffset.fromHours(-3, 30) } == "offset hours and minutes must share a sign");
      assert(message { try UtcOffset.fromHours(1, 60) } == "offset minutes out of range: -59 to 59");
      assert(UtcOffset.compare(UtcOffset.utc, new UtcOffset(-1) orelse panic()) == 1);
    }

    test("plain times") {
      let t = new PlainTime(23, 59, 59, 999_999_999) orelse panic();
      assert(t.hour == 23 && t.minute == 59 && t.second == 59 && t.nanosecond == 999_999_999);
      assert(t.nanosecondOfDay == 86_399_999_999_999i64);
      assert(PlainTime.midnight.nanosecondOfDay == 0i64);
      let back = PlainTime.fromNanosecondOfDay(t.nanosecondOfDay) orelse panic();
      assert(PlainTime.compare(back, t) == 0);
      assert((PlainTime.fromNanosecondOfDay(3_723_000_000_001i64) orelse panic()).toString() == "01:02:03.000000001");
      assert(message { try PlainTime.fromNanosecondOfDay(86_400_000_000_000i64) } == "nanosecond of day out of range: 0 to 86399999999999");
      assert(message { try PlainTime.fromNanosecondOfDay(-1i64) } == "nanosecond of day out of range: 0 to 86399999999999");
      assert(message { try new PlainTime(24, 0) } == "hour out of range: 0 to 23");
      assert(message { try new PlainTime(-1, 0) } == "hour out of range: 0 to 23");
      assert(message { try new PlainTime(0, 60) } == "minute out of range: 0 to 59");
      assert(message { try new PlainTime(0, 0, 60) } == "second out of range: 0 to 59");
      assert(message { try new PlainTime(0, 0, 0, -1) } == "nanosecond out of range: 0 to 999999999");
      assert(PlainTime.compare(new PlainTime(9, 30) orelse panic(), new PlainTime(9, 29, 59, 999_999_999) orelse panic()) == 1);
      assert(PlainTime.compare(PlainTime.midnight, new PlainTime(0, 0, 0, 1) orelse panic()) == -1);
    }

Date-times have the dates' range, and order by date, then time.

    test("plain date-times") {
      let dt = PlainDateTime.ymdHms(2026, 12, 30, 9, 30) orelse panic();
      assert(dt.date.year == 2026i64 && dt.date.month == 12 && dt.date.day == 30);
      assert(dt.time.hour == 9 && dt.time.minute == 30 && dt.time.second == 0 && dt.time.nanosecond == 0);
      assert(new PlainDateTime(new PlainDate(2026i64, 1, 1) orelse panic()).toString() == "2026-01-01T00:00:00");
      assert((PlainDateTime.ymdHms(0, 12, 31, 23, 59) orelse panic()).toString() == "0000-12-31T23:59:00");
      assert((PlainDateTime.ymdHms(-44, 3, 15, 12, 0) orelse panic()).toString() == "-000044-03-15T12:00:00");
      assert(dateTime(date(100_000_000_000i64, 12, 31), 23, 59, 59, 999_999_999).toString() == "+100000000000-12-31T23:59:59.999999999");
      assert(message { new PlainDateTime(try new PlainDate(100_000_000_001i64, 1, 1)) } == "date out of range: years -100000000000 to 100000000000");
      assert(message { new PlainDateTime(try new PlainDate(-100_000_000_001i64, 12, 31)) } == "date out of range: years -100000000000 to 100000000000");
      assert((PlainDateTime.ymdHms(-2_147_483_647 - 1, 1, 1, 0, 0) orelse panic()).toString() == "-2147483648-01-01T00:00:00");
      assert((PlainDateTime.ymdHms(2_147_483_647, 12, 31, 23, 0) orelse panic()).date.year == 2_147_483_647i64);
      assert(message { try PlainDateTime.ymdHms(2023, 2, 29, 0, 0) } == "day out of range for 2023-02: 1 to 28");
      assert(message { try PlainDateTime.ymdHms(2023, 13, 1, 0, 0) } == "month out of range: 1 to 12");
      assert(message { try PlainDateTime.ymdHms(2023, 1, 1, 24, 0) } == "hour out of range: 0 to 23");
      let later = PlainDateTime.ymdHms(2026, 12, 30, 9, 30, 0, 1) orelse panic();
      assert(PlainDateTime.compare(dt, later) == -1);
      assert(PlainDateTime.compare(later, dt) == 1);
      assert(PlainDateTime.compare(PlainDateTime.ymdHms(2027, 1, 1, 0, 0) orelse panic(), later) == 1);
      assert(PlainDateTime.compare(dt, PlainDateTime.ymdHms(2026, 12, 30, 9, 30) orelse panic()) == 0);
      assert(PlainDateTime.compare(PlainDateTime.ymdHms(-1, 12, 31, 23, 0) orelse panic(), PlainDateTime.ymdHms(0, 1, 1, 0, 0) orelse panic()) == -1);
      // Calendar arithmetic keeps the time.
      let end = PlainDateTime.ymdHms(2026, 1, 31, 23, 59, 59, 999_999_999) orelse panic();
      assert((end.plusDays(1) orelse panic()).toString() == "2026-02-01T23:59:59.999999999");
      assert((end.plusMonths(1) orelse panic()).toString() == "2026-02-28T23:59:59.999999999");
      assert((end.plusYears(-1) orelse panic()).toString() == "2025-01-31T23:59:59.999999999");
      assert(message { try dateTime(date(100_000_000_000i64, 12, 31)).plusDays(1) } == "date out of range: years -100000000000 to 100000000000");
    }

An offset date-time is an instant and the offset it was seen at; RFC
3339's example `1996-12-19T16:39:57-08:00` is 1996-12-20T00:39:57Z,
851,042,397 seconds after the epoch (Python's `datetime` agrees).

    test("offset date-times") {
      let pst = UtcOffset.fromHours(-8) orelse panic();
      let odt = (PlainDateTime.ymdHms(1996, 12, 19, 16, 39, 57) orelse panic()).atOffset(pst);
      let i = odt.toInstant() orelse panic();
      assert(parts(i) == "851042397 0");
      let again = i.toOffsetDateTime(pst) orelse panic();
      assert(PlainDateTime.compare(again.dateTime, odt.dateTime) == 0 && again.offset.seconds == pst.seconds);
      let utc = i.toOffsetDateTime(UtcOffset.utc) orelse panic();
      assert(utc.dateTime.toString() == "1996-12-20T00:39:57");
      assert(OffsetDateTime.compare(odt, utc) == -1);
      assert(OffsetDateTime.compare(utc, odt) == 1);
      assert(OffsetDateTime.compare(odt, odt) == 0);
      let earlier = (PlainDateTime.ymdHms(1996, 12, 20, 0, 0) orelse panic()).atOffset(UtcOffset.utc);
      assert(OffsetDateTime.compare(earlier, odt) == -1);
      let east = UtcOffset.fromHours(1) orelse panic();
      let west = UtcOffset.fromHours(-5) orelse panic();
      let last = instant(3_155_695_137_864_403_199i64, 999_999_999);
      assert(message { try last.toOffsetDateTime(east) } == "date out of range: years -100000000000 to 100000000000");
      assert((last.toOffsetDateTime(west) orelse panic()).toString() == "+100000000000-12-31T18:59:59.999999999-05:00");
      let first = instant(-3_155_695_262_167_219_200i64);
      assert(message { try first.toOffsetDateTime(west) } == "date out of range: years -100000000000 to 100000000000");
      assert((first.toOffsetDateTime(east) orelse panic()).toString() == "-100000000000-01-01T01:00:00+01:00");
      let past = dateTime(date(100_000_000_000i64, 12, 31), 23).atOffset(west);
      assert(message { try past.toInstant() } == "instant out of range: years -100000000000 to 100000000000");
      let before = dateTime(date(-100_000_000_000i64, 1, 1)).atOffset(east);
      assert(message { try before.toInstant() } == "instant out of range: years -100000000000 to 100000000000");
      let tenThousand = (PlainDateTime.ymdHms(9999, 12, 31, 23, 0) orelse panic()).atOffset(west);
      assert((tenThousand.toInstant() orelse panic()).toString() == "+010000-01-01T04:00:00Z");
    }

Each type's `equals` agrees with its `compare`: equal exactly when
`compare` gives 0. An offset date-time equals only the same date-time
at the same offset, as in java.time, not the same instant elsewhere.

    test("equality") {
      assert(instant(7i64, 7).equals(instant(7i64, 7)));
      assert(!instant(7i64, 7).equals(instant(7i64, 8)));
      assert(!instant(7i64, 7).equals(instant(8i64, 7)));
      assert(duration(-1i64, -5).equals(duration(-1i64, -5)));
      assert(!duration(-1i64, -5).equals(duration(-1i64)));
      assert(!duration(1i64).equals(duration(-1i64)));
      assert((UtcOffset.fromHours(1) orelse panic()).equals(new UtcOffset(3600) orelse panic()));
      assert(!UtcOffset.utc.equals(new UtcOffset(1) orelse panic()));
      let t = new PlainTime(9, 30, 0, 1) orelse panic();
      assert(t.equals(new PlainTime(9, 30, 0, 1) orelse panic()));
      assert(!t.equals(new PlainTime(9, 30) orelse panic()));
      assert(!t.equals(new PlainTime(9, 31, 0, 1) orelse panic()));
      let dt = PlainDateTime.ymdHms(2026, 12, 31, 9, 30) orelse panic();
      assert(dt.equals(PlainDateTime.ymdHms(2026, 12, 31, 9, 30) orelse panic()));
      assert(!dt.equals(PlainDateTime.ymdHms(2026, 12, 30, 9, 30) orelse panic()));
      assert(!dt.equals(PlainDateTime.ymdHms(2026, 12, 31, 9, 30, 1) orelse panic()));
      let utc = (PlainDateTime.ymdHms(1996, 12, 20, 0, 39, 57) orelse panic()).atOffset(UtcOffset.utc);
      let pst = (PlainDateTime.ymdHms(1996, 12, 19, 16, 39, 57) orelse panic()).atOffset(UtcOffset.fromHours(-8) orelse panic());
      assert((utc.toInstant() orelse panic()).equals(pst.toInstant() orelse panic()));
      assert(!utc.equals(pst) && !pst.equals(utc));
      assert(pst.equals((PlainDateTime.ymdHms(1996, 12, 19, 16, 39, 57) orelse panic()).atOffset(new UtcOffset(-28800) orelse panic())));
      assert(!utc.equals(dt.atOffset(UtcOffset.utc)));
    }

Nothing loses precision anywhere in the range: at points spread
across all of it, and at its ends, nanoseconds survive text, offsets,
and arithmetic.

    test("the whole range, exactly") {
      let first = -3_155_695_262_167_219_200i64;
      let last = 3_155_695_137_864_403_199i64;
      let step = (last - first) / 16i64 orelse panic();
      let tick = duration(0i64, 1);
      let offset = new UtcOffset(-86399) orelse panic();
      for (var k = 0i64; k <= 16i64; k += 1i64) {
        let seconds = if (k == 16i64) { last } else { first + k * step };
        for (let nanos of [0, 1, 999_999_999]) {
          let i = instant(seconds, nanos);
          let text = i.toString();
          assert((parseInstant(text) orelse panic()).equals(i)) { text };
          assert((parseInstant(formatInstant(i, { basic: true })) orelse panic()).equals(i)) { text };
          if (k > 0i64) {
            let seen = i.toOffsetDateTime(offset) orelse panic();
            assert((seen.toInstant() orelse panic()).equals(i)) { seen.toString() };
            assert((parseOffsetDateTime(seen.toString()) orelse panic()).equals(seen)) { seen.toString() };
            assert(((i.minus(tick) orelse panic()).plus(tick) orelse panic()).equals(i)) { text };
          }
          let fromStart = instant(first).until(i);
          assert((instant(first).plus(fromStart) orelse panic()).equals(i)) { text };
          assert((parseDuration(fromStart.toString()) orelse panic()).equals(fromStart)) { fromStart.toString() };
        }
      }
    }
