# Zoned date-times

An instant in a [time zone](zones.temper.md), with the date-time,
offset, and abbreviation seen there:
`2026-03-08T03:30:00-04:00[America/New_York]`, as RFC 9557 writes it.

    @json
    export class ZonedDateTime {
      public instant: Instant;
      public zone: TimeZone;
      public dateTime: PlainDateTime;
      public offset: UtcOffset;
      public abbreviation: String;

      /** Throws an `InvalidTimeValue` where the date there is outside the years. */
      public constructor(instant: Instant, zone: TimeZone): Void throws SolstiaError {
        this.instant = instant;
        this.zone = zone;
        let offset = zone.offsetAt(instant);
        this.offset = offset;
        this.dateTime = (try instant.toOffsetDateTime(offset)).dateTime;
        this.abbreviation = zone.abbreviationAt(instant);
      }

      public toOffsetDateTime(): OffsetDateTime { new OffsetDateTime(dateTime, offset) }

Exact durations add to the instant; days, months, and years to the
wall time, which the zone then reads as `disambiguation` says (see
[arithmetic](#arithmetic)).

      /** The instant `duration` later, here. */
      public plus(duration: Duration): ZonedDateTime throws SolstiaError { try new ZonedDateTime(try instant.plus(duration), zone) }

      /** The instant `duration` earlier, here. */
      public minus(duration: Duration): ZonedDateTime throws SolstiaError { try new ZonedDateTime(try instant.minus(duration), zone) }

      /** The same wall time `days` later, here, as `disambiguation` says for gaps and overlaps. */
      public plusDays(days: Int, disambiguation: Disambiguation = Disambiguation.compatible): ZonedDateTime throws SolstiaError {
        try (try dateTime.plusDays(days)).atZone(zone, disambiguation)
      }

      /** The same wall time `months` later, on the same day or the month's last. */
      public plusMonths(months: Int, disambiguation: Disambiguation = Disambiguation.compatible): ZonedDateTime throws SolstiaError {
        try (try dateTime.plusMonths(months)).atZone(zone, disambiguation)
      }

      /** The same wall time `years` later, on the same day or, from February 29th, the 28th. */
      public plusYears(years: Int, disambiguation: Disambiguation = Disambiguation.compatible): ZonedDateTime throws SolstiaError {
        try (try dateTime.plusYears(years)).atZone(zone, disambiguation)
      }

      /** By instant, then by zone id, in code-point order. */
      public static compare(a: ZonedDateTime, b: ZonedDateTime): Int {
        let instants = Instant.compare(a.instant, b.instant);
        if (instants != 0) { return instants; }
        let ids = a.zone.id <=> b.zone.id;
        if (ids < 0) { -1 } else if (ids > 0) { 1 } else { 0 }
      }

      /** The same instant in a zone of the same id, as `compare` gives 0. */
      public equals(other: ZonedDateTime): Boolean { instant.equals(other.instant) && zone.id == other.zone.id }

      /** With the offset as digits, even for UTC (`+00:00`), and the zone's id in brackets. */
      public toString(): String {
        "${plainDateTimeText(dateTime.date, dateTime.time, defaultOptions)}${offsetText(offset.seconds, false)}[${zone.id}]"
      }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): ZonedDateTime throws JsonError {
        if (t is JsonString) {
          parseZonedDateTime(t.content) orelse throw new JsonShapeError("expected ZonedDateTime")
        } else {
          throw new JsonShapeError("expected ZonedDateTime")
        }
      }
    }

## Reading

RFC 9557's text: an RFC 3339 date-time, as [text](text.temper.md#whats-read)
reads one, then its zone in brackets, then any annotations.

- **The offset** must be one the zone has at that wall time, which
  also picks the instant in an overlap; any other is an error, as JS
  Temporal's `offset: 'reject'`, its default, has it. An offset written
  to the minute (`-04:56`, as RFC 3339 and Temporal write them) matches
  the zone's rounded to the minute (`-04:56:02`, New York's local mean
  time); one with seconds must match exactly.
- **`Z`, or `-00:00`**, which RFC 9557 makes the same, gives the
  instant exactly, at whatever offset the zone has then.
- **No offset** reads the wall time as `disambiguation` says.
- **The zone:** a tz id, matched exactly, or an offset, `[+05:30]`;
  a `!` before it, RFC 9557's "critical", changes nothing.
- **Annotations** after it, `[key=value]`: `u-ca` (the calendar) must
  be `iso8601`; others are ignored, unless critical (`[!key=value]`),
  which is an error, as RFC 9557 asks.

Every error is an `InvalidTimeText`; those of the zone or the range
come at position 0.

    export let parseZonedDateTime(text: String, disambiguation: Disambiguation = Disambiguation.compatible): ZonedDateTime throws SolstiaError {
      let r = new Reader(text);
      let c = r.cps;
      let dateTime = try readDateTime(r);
      let offsetStart = r.at;
      let hasOffset = isOffsetStart(r);
      var offset = 0;
      var exact = false;
      var toMinute = false;
      if (hasOffset) {
        let utcSign = c[r.at] != char'+';
        offset = try readOffset(r, if (r.basic) { basicForm } else { extendedForm });
        exact = utcSign && offset == 0;
        // Hours and minutes, or hours alone, but no seconds.
        toMinute = r.at - offsetStart <= (if (r.basic) { 5 } else { 6 });
      }
      try expect(r, char'[', "'['");
      if (r.at < c.length && c[r.at] == char'!') { r.at += 1; }
      let idStart = r.at;
      let zone = if (r.at < c.length && (c[r.at] == char'+' || c[r.at] == char'-')) {
        let seconds = try readOffset(r, eitherForm);
        TimeZone.fromOffset(new UtcOffset(seconds) orelse panic())
      } else {
        while (r.at < c.length && c[r.at] != char']') { r.at += 1; }
        if (r.at == idStart) { throw textError("expected a time zone", idStart); }
        if (!(r.at < c.length)) { throw textError("expected ']'", r.at); }
        let id = textBetween(c, idStart, r.at);
        TimeZone.fromId(id) orelse throw textError("unknown time zone: ${id}", idStart)
      };
      try expect(r, char']', "']'");
      while (r.at < c.length && c[r.at] == char'[') { try readAnnotation(r); }
      try readEnd(r);
      let found = do {
        if (exact) {
          new ZonedDateTime(new OffsetDateTime(dateTime, UtcOffset.utc).toInstant(), zone)
        } else if (hasOffset) {
          zonedWithOffset(dateTime, zone, offset, toMinute)
        } else {
          dateTime.atZone(zone, disambiguation)
        }
      } catch (e) {
        throw textError(e.message, 0)
      };
      if (found == null) {
        throw textError("offset ${offsetText(offset, false)} doesn't match ${zone.id}", offsetStart);
      }
      found
    }

The wall time in the zone at the offset, or null if the zone hasn't
that offset then.

    let zonedWithOffset(dateTime: PlainDateTime, zone: TimeZone, offset: Int, toMinute: Boolean): ZonedDateTime? throws SolstiaError {
      for (let i of try zone.possibleInstants(dateTime)) {
        let seconds = zone.offsetAt(i).seconds;
        if (seconds == offset || toMinute && roundToMinute(seconds) == offset) { return try new ZonedDateTime(i, zone); }
      }
      null
    }

To the nearest minute, halves away from zero, as JS Temporal rounds
offsets.

    let roundToMinute(seconds: Int): Int {
      if (seconds < 0) { -roundToMinute(-seconds) } else { (seconds + 30) / 60 * 60 }
    }

    let textBetween(cps: List<Int>, start: Int, end: Int): String {
      let out = new StringBuilder();
      for (var k = start; k < end; k += 1) { out.appendCodePoint(cps[k]) orelse panic(); }
      out.toString()
    }

An annotation, `[key=value]` or `[!key=value]`: a key of lower-case
letters, digits, `_`, and `-`, starting with a letter or `_`, and a
value of letters and digits, maybe in parts between `-`.

    let readAnnotation(r: Reader): Void throws SolstiaError {
      let c = r.cps;
      r.at += 1;
      let critical = r.at < c.length && c[r.at] == char'!';
      if (critical) { r.at += 1; }
      let keyStart = r.at;
      if (!(r.at < c.length && (isLowerLetter(c[r.at]) || c[r.at] == char'_'))) {
        throw textError("expected an annotation key", r.at);
      }
      while (r.at < c.length && (isLowerLetter(c[r.at]) || isDigit(c[r.at]) || c[r.at] == char'_' || c[r.at] == char'-')) {
        r.at += 1;
      }
      let key = textBetween(c, keyStart, r.at);
      try expect(r, char'=', "'='");
      let valueStart = r.at;
      while (true) {
        if (!(r.at < c.length && isLetterOrDigit(c[r.at]))) { throw textError("expected an annotation value", r.at); }
        while (r.at < c.length && isLetterOrDigit(c[r.at])) { r.at += 1; }
        if (r.at < c.length && c[r.at] == char'-') { r.at += 1; } else { break; }
      }
      let value = textBetween(c, valueStart, r.at);
      try expect(r, char']', "']'");
      if (key == "u-ca") {
        if (value != "iso8601") { throw textError("only the iso8601 calendar", valueStart); }
      } else if (critical) {
        throw textError("unknown critical annotation: ${key}", keyStart);
      }
    }

    let isLowerLetter(c: Int): Boolean { c >= char'a' && c <= char'z' }
    let isLetterOrDigit(c: Int): Boolean { isLowerLetter(c) || c >= char'A' && c <= char'Z' || isDigit(c) }

## Tests

The tests use [zones'](zones.temper.md#tests) helpers, such as `zone`
and `zoned`.

Instants and date-times convert to zoned date-times directly.

    test("to zoned date-times") {
      let ny = zone("America/New_York");
      let i = utcInstant("2026-12-31T17:00:00Z");
      assert((i.toZonedDateTime(ny) orelse panic()).toString() == "2026-12-31T12:00:00-05:00[America/New_York]");
      let dt = PlainDateTime.ymdHms(2026, 3, 8, 2, 30) orelse panic();
      assert((dt.atZone(ny) orelse panic()).toString() == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert((dt.atZone(ny, Disambiguation.earlier) orelse panic()).toString() == "2026-03-08T01:30:00-05:00[America/New_York]");
      assert(message { try dt.atZone(ny, Disambiguation.reject) } == "local time skipped in America/New_York: 2026-03-08T02:30:00");
    }

### Reading RFC 9557

A zoned date-time reads back from its text, and the offset picks the
instant in an overlap. An offset the zone doesn't have at that wall
time is an error, as in JS Temporal by default; without one, the wall
time is read as `disambiguation` says; and with `Z`, the instant is
exact, whatever the zone's offset.

    let parsedText(text: String, d: Disambiguation = Disambiguation.compatible): String {
      do { parseZonedDateTime(text, d).toString() } catch (e) { e.message }
    }

    test("reading zoned date-times") {
      for (let t of [
        "2026-03-08T03:30:00-04:00[America/New_York]", "2026-07-04T12:00:00-04:00[US/Eastern]",
        "2026-07-04T12:00:00.5-04:00[America/New_York]", "2027-01-01T01:30:00+05:30[+05:30]",
        "2026-12-31T20:00:00+00:00[+00:00]", "2026-12-31T20:00:00+00:00[UTC]",
        "1800-01-01T00:00:00-04:56:02[America/New_York]", "-100000000000-01-01T09:18:59+09:18:59[Asia/Tokyo]",
        "+100000000000-12-31T18:59:59.999999999-05:00[America/New_York]",
      ]) {
        assert(parsedText(t) == t) { parsedText(t) };
      }
      let ny = "2026-07-04T12:00:00-04:00[America/New_York]";
      assert(parsedText("2026-07-04T12:00-04:00[America/New_York]") == ny);
      assert(parsedText("2026-07-04 12:00:00-04:00[!America/New_York]") == ny);
      assert(parsedText("20260704T120000-0400[America/New_York]") == ny);
      assert(parsedText("2026-07-04T16:00:00Z[America/New_York]") == ny);
      assert(parsedText("2026-07-04t16:00:00z[America/New_York]") == ny);
      assert(parsedText("2026-07-04T16:00:00-00:00[America/New_York]") == ny);
      assert(parsedText("2026-07-04T12:00:00[America/New_York]") == ny);
      assert(parsedText("2027-01-01T01:30:00+05:30[+0530]") == "2027-01-01T01:30:00+05:30[+05:30]");
      // In an overlap, the offset says which; in a gap, the disambiguation.
      assert((parseZonedDateTime("2026-11-01T01:30:00-04:00[America/New_York]") orelse panic()).instant.toString() == "2026-11-01T05:30:00Z");
      assert((parseZonedDateTime("2026-11-01T01:30:00-05:00[America/New_York]") orelse panic()).instant.toString() == "2026-11-01T06:30:00Z");
      assert(parsedText("2026-11-01T01:30:00[America/New_York]", Disambiguation.later) == "2026-11-01T01:30:00-05:00[America/New_York]");
      assert(parsedText("2026-03-08T02:30:00[America/New_York]") == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert(parsedText("2026-03-08T02:30:00[America/New_York]", Disambiguation.earlier) == "2026-03-08T01:30:00-05:00[America/New_York]");
      assert(parsedText("2026-03-08T02:30:00[America/New_York]", Disambiguation.reject) == "local time skipped in America/New_York: 2026-03-08T02:30:00 at 0");
      // Offsets the zone doesn't have then.
      assert(parsedText("2026-07-04T12:00:00-05:00[America/New_York]") == "offset -05:00 doesn't match America/New_York at 19");
      assert(parsedText("2026-03-08T02:30:00-05:00[America/New_York]") == "offset -05:00 doesn't match America/New_York at 19");
      assert(parsedText("2026-03-08T02:30:00-05:00[America/New_York]", Disambiguation.later) == "offset -05:00 doesn't match America/New_York at 19");
      assert(parsedText("2027-01-01T01:30:00+05:00[+05:30]") == "offset +05:00 doesn't match +05:30 at 19");
      assert(parsedText("2026-07-04T12:00:00+00:00[America/New_York]") == "offset +00:00 doesn't match America/New_York at 19");
      // An offset written to the minute matches the zone's rounded, as JS
      // Temporal writes them; one with seconds must match exactly.
      assert(parsedText("1800-01-01T00:00:00-04:56[America/New_York]") == "1800-01-01T00:00:00-04:56:02[America/New_York]");
      assert(parsedText("18000101T000000-0456[America/New_York]") == "1800-01-01T00:00:00-04:56:02[America/New_York]");
      assert(parsedText("1800-01-01T00:00:00-00:01[Europe/London]") == "1800-01-01T00:00:00-00:01:15[Europe/London]");
      assert(parsedText("1880-01-01T00:00:00+09:19[Asia/Tokyo]") == "1880-01-01T00:00:00+09:18:59[Asia/Tokyo]");
      assert(parsedText("1880-01-01T00:00:00+09:18[Asia/Tokyo]") == "offset +09:18 doesn't match Asia/Tokyo at 19");
      assert(parsedText("1800-01-01T00:00:00-04:57[America/New_York]") == "offset -04:57 doesn't match America/New_York at 19");
      assert(parsedText("1800-01-01T00:00:00-04:56:00[America/New_York]") == "offset -04:56 doesn't match America/New_York at 19");
      // Annotations after the zone: the ISO calendar, and others unless critical.
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][u-ca=iso8601]") == ny);
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][!u-ca=iso8601][foo=bar-Baz9][_x-1=2]") == ny);
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][u-ca=gregory]") == "only the iso8601 calendar at 49");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][!foo=bar]") == "unknown critical annotation: foo at 45");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][Foo=bar]") == "expected an annotation key at 44");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][foo]") == "expected '=' at 47");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][foo=]") == "expected an annotation value at 48");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][foo=a-]") == "expected an annotation value at 50");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][foo=bar") == "expected ']' at 51");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York][UTC]") == "expected an annotation key at 44");
      // The zone itself.
      assert(parsedText("2026-07-04T12:00:00-04:00") == "expected '[' at 25");
      assert(parsedText("2026-07-04T12:00:00-04:00[]") == "expected a time zone at 26");
      assert(parsedText("2026-07-04T12:00:00-04:00[!]") == "expected a time zone at 27");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York") == "expected ']' at 42");
      assert(parsedText("2026-07-04T12:00:00-04:00[Mars/Olympus_Mons]") == "unknown time zone: Mars/Olympus_Mons at 26");
      assert(parsedText("2026-07-04T12:00:00-04:00[america/new_york]") == "unknown time zone: america/new_york at 26");
      assert(parsedText("2026-07-04T12:00:00-04:00[America/New_York]x") == "unexpected text at 43");
      assert(parsedText("2027-01-01T01:30:00+05:30[+5]") == "expected 2 digits at 27");
      assert(parsedText("2027-01-01T01:30:00+05:30[+05:30x]") == "expected ']' at 32");
      assert(parsedText("2026-07-04T12:00:00-04[America/New_York]") == ny);
      assert(parsedText("2026-07-04T12:00:00+24:00[America/New_York]") == "offset hours out of range: 00 to 23 at 20");
      assert(parsedText("2026-02-30T12:00:00-05:00[America/New_York]") == "day out of range for 2026-02: 01 to 28 at 8");
      // Past the ends of the range.
      assert(parsedText("+100000000000-12-31T23:59:59Z[Asia/Tokyo]") == "date out of range: years -100000000000 to 100000000000 at 0");
      assert(parsedText("+100000000000-12-31T23:59:59-05:00[America/New_York]") == "instant out of range: years -100000000000 to 100000000000 at 0");
      // Errors are text errors, with the position.
      let position = do { parseZonedDateTime("2026-07-04T12:00:00-05:00[America/New_York]"); 0 } catch (e) { if (e is InvalidTimeText) { e.position } else { -1 } };
      assert(position == 19) { position.toString() };
    }

JSON is the same text.

    test("zoned date-times in JSON") {
      let a = ZonedDateTime.jsonAdapter();
      assert(jsonBack(a, "\"2026-07-04T12:00-04:00[US/Eastern]\"") == "\"2026-07-04T12:00:00-04:00[US/Eastern]\"");
      assert(jsonBack(a, "\"2026-11-01T01:30:00-05:00[America/New_York]\"") == "\"2026-11-01T01:30:00-05:00[America/New_York]\"");
      assert(jsonError(a, "\"2026-07-04T12:00:00-05:00[America/New_York]\"") == "expected ZonedDateTime");
      assert(jsonError(a, "\"2026-07-04T12:00:00-04:00\"") == "expected ZonedDateTime");
      assert(jsonError(a, "0") == "expected ZonedDateTime");
    }

### Order and equality

By instant, then by zone id, in code-point order: the same instant in
two zones isn't equal, as in JS Temporal, whose `compare` looks at the
instant alone.

    let zdt(text: String): ZonedDateTime { parseZonedDateTime(text) orelse panic() }

    test("zoned date-time order") {
      let ny = zdt("2026-11-01T01:30:00-04:00[America/New_York]");
      let eastern = zdt("2026-11-01T01:30:00-04:00[US/Eastern]");
      let later = zdt("2026-11-01T01:30:00-05:00[America/New_York]");
      let utc = zdt("2026-11-01T05:30:00+00:00[UTC]");
      let plus = zdt("2026-11-01T05:30:00+00:00[+00:00]");
      assert(ZonedDateTime.compare(ny, eastern) == -1);
      assert(ZonedDateTime.compare(eastern, ny) == 1);
      assert(!ny.equals(eastern) && !eastern.equals(ny));
      assert(ZonedDateTime.compare(ny, later) == -1 && ZonedDateTime.compare(later, ny) == 1);
      assert(ZonedDateTime.compare(eastern, later) == -1);
      assert(!ny.equals(later));
      let again = zdt("2026-11-01T05:30:00Z[America/New_York]");
      assert(ZonedDateTime.compare(ny, again) == 0 && ny.equals(again));
      assert(ZonedDateTime.compare(plus, utc) == -1 && !plus.equals(utc));
      assert(ZonedDateTime.compare(utc, ny) == 1);
      let nano = zdt("2026-11-01T01:30:00.000000001-04:00[America/New_York]");
      assert(ZonedDateTime.compare(ny, nano) == -1 && !ny.equals(nano));
    }

### Arithmetic

Days, months, and years add to the wall time, which the zone then
reads as `disambiguation` says, as JS Temporal adds them; exact
durations add to the instant. A day later at noon, across New York's
spring gap, is 23 hours on; 24 hours on is 1 p.m. Expected values from
Python's `zoneinfo` (wall-clock `timedelta` addition, fold 0 for
compatible and 1 for the other).

    let zonedText(f: ZonedAttempt): String {
      do { f().toString() } catch (e) { e.message }
    }

    @fun interface ZonedAttempt(): ZonedDateTime throws SolstiaError;

    test("zoned arithmetic") {
      let noon = zdt("2026-03-07T12:00:00-05:00[America/New_York]");
      assert(zonedText { try noon.plusDays(1) } == "2026-03-08T12:00:00-04:00[America/New_York]");
      assert(zonedText { try noon.plus(try parseDuration("PT24H")) } == "2026-03-08T13:00:00-04:00[America/New_York]");
      let early = zdt("2026-03-07T02:30:00-05:00[America/New_York]");
      assert(zonedText { try early.plusDays(1) } == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert(zonedText { try early.plusDays(1, Disambiguation.earlier) } == "2026-03-08T01:30:00-05:00[America/New_York]");
      assert(zonedText { try early.plusDays(1, Disambiguation.reject) } == "local time skipped in America/New_York: 2026-03-08T02:30:00");
      let before = zdt("2026-10-31T01:30:00-04:00[America/New_York]");
      assert(zonedText { try before.plusDays(1) } == "2026-11-01T01:30:00-04:00[America/New_York]");
      assert(zonedText { try before.plusDays(1, Disambiguation.later) } == "2026-11-01T01:30:00-05:00[America/New_York]");
      let second = zdt("2026-11-01T01:30:00-05:00[America/New_York]");
      assert(zonedText { try second.plusDays(1) } == "2026-11-02T01:30:00-05:00[America/New_York]");
      assert(zonedText { try second.plusDays(-1) } == "2026-10-31T01:30:00-04:00[America/New_York]");
      let first = zdt("2026-11-01T01:30:00-04:00[America/New_York]");
      let hour = parseDuration("PT1H") orelse panic();
      assert(zonedText { try first.plus(hour) } == "2026-11-01T01:30:00-05:00[America/New_York]");
      assert(zonedText { try second.minus(hour) } == "2026-11-01T01:30:00-04:00[America/New_York]");
      assert(zonedText { try zdt("2026-01-31T09:00:00-05:00[America/New_York]").plusMonths(1) } == "2026-02-28T09:00:00-05:00[America/New_York]");
      assert(zonedText { try zdt("2026-02-08T02:30:00-05:00[America/New_York]").plusMonths(1) } == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert(zonedText { try zdt("2024-02-29T12:00:00-05:00[America/New_York]").plusYears(1) } == "2025-02-28T12:00:00-05:00[America/New_York]");
      assert(zonedText { try zdt("2026-07-04T12:00:00-04:00[America/New_York]").plusYears(-1, Disambiguation.reject) } == "2025-07-04T12:00:00-04:00[America/New_York]");
      // Samoa's skipped day.
      let apia = zdt("2011-12-29T12:00:00-10:00[Pacific/Apia]");
      assert(zonedText { try apia.plusDays(1) } == "2011-12-31T12:00:00+14:00[Pacific/Apia]");
      assert(zonedText { try apia.plusDays(1, Disambiguation.earlier) } == "2011-12-29T12:00:00-10:00[Pacific/Apia]");
      assert(zonedText { try apia.plus(try parseDuration("PT24H")) } == "2011-12-31T12:00:00+14:00[Pacific/Apia]");
      // The ends of the range.
      let last = zdt("+100000000000-12-31T12:00:00-05:00[America/New_York]");
      assert(zonedText { try last.plus(try parseDuration("PT12H")) } == "instant out of range: years -100000000000 to 100000000000");
      assert(zonedText { try last.plusDays(1) } == "date out of range: years -100000000000 to 100000000000");
      assert(zonedText { try last.plus(try parseDuration("PT6H59M59.999999999S")) } == "+100000000000-12-31T18:59:59.999999999-05:00[America/New_York]");
    }
