# Time zones

A time zone maps instants to the offsets and abbreviations its clocks
showed, and wall-clock times back to instants. Solstia's zones are the
tz database's (also called IANA's or Olson's), every zone and link,
bundled in [the data](tzdb.temper.md), so every backend has the same
answers, before 1970 too, whatever its host has.

- **Before a zone's first transition**, its first offset, usually local
  mean time (`LMT`, -04:56:02 in New York), back to the start of the
  range.
- **After its last listed transition**, its rule for the future, the
  tz database's POSIX rule (`EST5EDT,M3.2.0,M11.1.0`), out to the end
  of the range: every year has its daylight time.
- **Links** (`US/Eastern`, `Asia/Calcutta`) are zones of their own
  name with their target's data, as java.time and JS Temporal keep the
  name asked for.

## Wall times

A wall time can happen once, never (in a gap, when clocks jump ahead),
or twice (in an overlap, when they go back). A `Disambiguation` says
which instant to take, as JS Temporal's `disambiguation` does:

- `compatible`, the default: in a gap, as if clocks hadn't jumped yet
  (2:30 in New York's spring gap is 3:30 daylight time); in an overlap,
  the earlier. java.time and RFC 5545 do the same.
- `earlier` and `later`: in an overlap, the earlier or later instant;
  in a gap, the wall time read with the offset after the jump (so,
  earlier: 1:30 standard time) or before it (later: 3:30 daylight time).
- `reject`: an `InvalidTimeValue` for a time in a gap or an overlap.

Each is a static member, such as `Disambiguation.earlier`.

    export class Disambiguation {
      private kind: Int;
      private constructor(kind: Int) { this.kind = kind; }

      public static let compatible: Disambiguation = new Disambiguation(0);
      public static let earlier: Disambiguation = new Disambiguation(1);
      public static let later: Disambiguation = new Disambiguation(2);
      public static let reject: Disambiguation = new Disambiguation(3);

      public get isEarlier(): Boolean { kind == 1 }
      public get isLater(): Boolean { kind == 2 }
      public get isReject(): Boolean { kind == 3 }
    }

## TimeZone

A zone by its tz id, or a fixed offset. Each `fromId` decodes the
zone's data, so keep the zone to use it again.

    export class TimeZone {
      /** The id asked for: `America/New_York`, a link such as `US/Eastern`, or an offset such as `+05:30`. */
      public id: String;
      private offsets: List<Int>;
      private abbreviations: List<String>;
      private times: List<Int64>;
      private types: List<Int>;
      // The rule for the future: the standard type, and, with daylight
      // time, its type and when it starts and ends each year, each a day
      // (POSIX's `Mm.w.d`, packed as `(m - 1) * 35 + (w - 1) * 7 + d`) and
      // a local time in seconds.
      private rule: List<Int>;

      private constructor(
        id: String, offsets: List<Int>, abbreviations: List<String>, times: List<Int64>, types: List<Int>, rule: List<Int>,
      ) {
        this.id = id;
        this.offsets = offsets;
        this.abbreviations = abbreviations;
        this.times = times;
        this.types = types;
        this.rule = rule;
      }

      /** Throws an `InvalidTimeValue` for an id the tz database doesn't have; ids match exactly. */
      public static fromId(id: String): TimeZone throws SolstiaError {
        let k = tzIndex.getOr(id, -1);
        if (k < 0) { throw new InvalidTimeValue("unknown time zone: ${id}"); }
        let r = new Digits(tzZones[k]);
        let offsets = new ListBuilder<Int>();
        let abbreviations = new ListBuilder<String>();
        let typeCount = readSmall(r);
        for (var i = 0; i < typeCount; i += 1) {
          offsets.add(unflagSigned(readSmall(r)));
          abbreviations.add(tzAbbreviationList[readSmall(r)]);
        }
        let times = new ListBuilder<Int64>();
        let types = new ListBuilder<Int>();
        let count = readSmall(r);
        var t = 0i64;
        for (var i = 0; i < count; i += 1) {
          let step = readLarge(r);
          t = if (i == 0) { unflagSigned64(step) } else { t + unflag64(step) };
          times.add(t);
          types.add(readSmall(r));
        }
        let standard = readSmall(r) - 1;
        let daylight = readSmall(r) - 1;
        let rule = if (daylight < 0) {
          [standard]
        } else {
          let startDay = readSmall(r);
          let startTime = unflagSigned(readSmall(r));
          let endDay = readSmall(r);
          [standard, daylight, startDay, startTime, endDay, unflagSigned(readSmall(r))]
        };
        new TimeZone(id, offsets.toList(), abbreviations.toList(), times.toList(), types.toList(), rule)
      }

      /** A zone always at `offset`, whose id and abbreviation are the offset's text. */
      public static fromOffset(offset: UtcOffset): TimeZone {
        new TimeZone(offset.toString(), [offset.seconds], [offset.toString()], [], [], [0])
      }

      /** Every id `fromId` knows, zones and links, sorted. */
      public static availableIds(): List<String> { tzIdList }

      /** The offset from UTC at `instant`. */
      public offsetAt(instant: Instant): UtcOffset { new UtcOffset(offsets[typeAt(instant.seconds)]) orelse panic() }

      /** The abbreviation at `instant`: `EST`, `BST`, or, where the tz database has none, the offset as `+0530`. */
      public abbreviationAt(instant: Instant): String { abbreviations[typeAt(instant.seconds)] }

      /** The instants with this wall time here, in order: none in a gap, two in an overlap. */
      public possibleInstants(dateTime: PlainDateTime): List<Instant> throws SolstiaError {
        let out = new ListBuilder<Instant>();
        for (let seconds of candidates(localSeconds(dateTime))) {
          out.add(try new Instant(seconds, dateTime.time.nanosecond));
        }
        out.toList()
      }

      /** The instant of this wall time here, as `disambiguation` says for gaps and overlaps. */
      public instantOf(dateTime: PlainDateTime, disambiguation: Disambiguation = Disambiguation.compatible): Instant throws SolstiaError {
        let local = localSeconds(dateTime);
        let found = candidates(local);
        let seconds = if (found.length == 1) {
          found[0]
        } else if (found.length == 2) {
          if (disambiguation.isReject) { throw new InvalidTimeValue("local time repeated in ${id}: ${dateTime.toString()}"); }
          if (disambiguation.isLater) { found[1] } else { found[0] }
        } else {
          if (disambiguation.isReject) { throw new InvalidTimeValue("local time skipped in ${id}: ${dateTime.toString()}"); }
          // Earlier reads the wall time with the offset after the gap, which
          // is larger; the others with the one before.
          let gapOffset = if (disambiguation.isEarlier) { localOffsetAfter(local) } else { localOffsetBefore(local) };
          local - gapOffset.toInt64()
        };
        try new Instant(seconds, dateTime.time.nanosecond)
      }

A wall time's instants are among those its offsets a day before and
after give (JS Temporal finds a gap's offsets the same way): an offset is
never a day or more, and a zone's changes are days apart (at least a
week in 2026f), so no others can be. Each is kept if the zone has that
offset there.

      private candidates(local: Int64): List<Int64> {
        let before = localOffsetBefore(local);
        let after = localOffsetAfter(local);
        let out = new ListBuilder<Int64>();
        // The larger offset gives the earlier instant.
        let first = if (before > after) { before } else { after };
        let second = if (before > after) { after } else { before };
        if (offsets[typeAt(local - first.toInt64())] == first) { out.add(local - first.toInt64()); }
        if (second != first && offsets[typeAt(local - second.toInt64())] == second) { out.add(local - second.toInt64()); }
        out.toList()
      }

      private localOffsetBefore(local: Int64): Int { offsets[typeAt(local - secondsPerDay64)] }
      private localOffsetAfter(local: Int64): Int { offsets[typeAt(local + secondsPerDay64)] }

The type at a time in seconds: before the first transition, the first
type; after the last, the rule's; between, the last transition's at or
before it. Times may be a day outside the instant range.

      private typeAt(seconds: Int64): Int {
        let n = times.length;
        if (n > 0 && seconds < times[0]) { return 0; }
        if (n == 0 || seconds > times[n - 1]) { return ruleTypeAt(seconds); }
        var lo = 0;
        var hi = n - 1;
        while (lo < hi) {
          let mid = (lo + hi + 1) / 2;
          if (times[mid] <= seconds) { lo = mid; } else { hi = mid - 1; }
        }
        types[lo]
      }

Daylight time by the rule, in the instant's year in UTC, as Python's
`zoneinfo` counts: it starts at its local standard time and ends at
its local daylight time. Where it ends before it starts in the year
(the southern hemisphere's summers, and Dublin's winters), it's
daylight time outside the span between.

      private ruleTypeAt(seconds: Int64): Int {
        if (rule.length == 1) { return rule[0]; }
        let clamped = if (seconds < minInstantSeconds) {
          minInstantSeconds
        } else if (seconds > maxInstantSeconds) {
          maxInstantSeconds
        } else {
          seconds
        };
        let year = (dateOfEpochDay(floorDivide64(clamped, secondsPerDay64)) orelse panic()).year;
        let start = ruleSeconds(year, rule[2], rule[3]) - offsets[rule[0]].toInt64();
        let end = ruleSeconds(year, rule[4], rule[5]) - offsets[rule[1]].toInt64();
        let daylight = if (start < end) {
          start <= seconds && seconds < end
        } else {
          !(end <= seconds && seconds < start)
        };
        if (daylight) { rule[1] } else { rule[0] }
      }
    }

A wall time as seconds since the epoch, read as if in UTC.

    let localSeconds(dateTime: PlainDateTime): Int64 {
      epochDay(dateTime.date) * secondsPerDay64 + secondOfDay(dateTime.time).toInt64()
    }

The local seconds of a rule's day in `year`: POSIX's `Mm.w.d`, the
`w`th weekday `d` (0 for Sunday) of month `m`, where week 5 is the
last, at `time` seconds after its midnight (negative, or past 24
hours, for some zones).

    let ruleSeconds(year: Int64, packed: Int, time: Int): Int64 {
      let month = packed / 35 + 1;
      let week = packed % 35 / 7 + 1;
      let weekday = packed % 7;
      let first = daysFromCivil(year, month, 1);
      var day = 1 + (weekday - weekdayOf(first) + 7) % 7 + (week - 1) * 7;
      let last = daysInMonth(year, month);
      while (day > last) { day -= 7; }
      (first + (day - 1).toInt64()) * secondsPerDay64 + time.toInt64()
    }

The day of the week of an epoch day, 0 for Sunday: 1970-01-01 was a
Thursday.

    let weekdayOf(day: Int64): Int {
      if (day >= -smallDays && day <= smallDays) {
        let d = (day.toInt32() orelse panic()) % 7;
        (d + 11) % 7
      } else {
        let d = (day - floorDivide64(day, 7i64) * 7i64).toInt32() orelse panic();
        (d + 4) % 7
      }
    }

The ids, abbreviations, and each id's zone in the data, read once.

    let tzIdList: List<String> = tzIds.split(" ");
    let tzAbbreviationList: List<String> = tzAbbreviations.split(" ");
    let tzIndex: Map<String, Int> = indexIds();

    let indexIds(): Map<String, Int> {
      let ids = new MapBuilder<String, Int>();
      let r = new Digits(tzZoneOf);
      for (let id of tzIdList) { ids.set(id, readSmall(r)); }
      ids.toMap()
    }

## Decoding

The data's numbers are varints of base-64 digits (`A` to `Z`, `a` to
`z`, `0` to `9`, `-`, and `_`), five bits each, low bits first, with
digits from 32 up continuing: see `scripts/tzdb.py`. Most fit an `Int`
in six digits, so only transition times are read as `Int64`s.

    class Digits {
      public text: String;
      public var at: StringIndex;

      public constructor(text: String) {
        this.text = text;
        this.at = String.begin;
      }
    }

    let digitValue(r: Digits): Int {
      let c = r.text[r.at];
      r.at = r.text.next(r.at);
      if (c >= char'a') {
        c - char'a' + 26
      } else if (c == char'_') {
        63
      } else if (c >= char'A') {
        c - char'A'
      } else if (c >= char'0') {
        c - char'0' + 52
      } else {
        62
      }
    }

    let readSmall(r: Digits): Int {
      var n = 0;
      var scale = 1;
      while (true) {
        let v = digitValue(r);
        if (v < 32) { return n + v * scale; }
        n += (v - 32) * scale;
        scale *= 32;
      }
    }

    let readLarge(r: Digits): Int64 {
      var n = 0i64;
      var scale = 1i64;
      while (true) {
        let v = digitValue(r);
        if (v < 32) { return n + v.toInt64() * scale; }
        n += (v - 32).toInt64() * scale;
        scale *= 32i64;
      }
    }

Zigzagged numbers are 0, -1, 1, -2, ...; flagged ones are minutes
times 2 when whole, or else seconds times 2 plus 1.

    let unzigzag(n: Int): Int { if (n % 2 == 0) { n / 2 } else { -(n + 1) / 2 } }

    let unzigzag64(n: Int64): Int64 {
      let half = n / 2i64 orelse panic();
      if (n - half * 2i64 == 0i64) { half } else { -half - 1i64 }
    }

    let unflagSigned(n: Int): Int {
      if (n % 2 == 0) { unzigzag(n / 2) * 60 } else { unzigzag(n / 2) }
    }

    let unflag64(n: Int64): Int64 {
      let half = n / 2i64 orelse panic();
      if (n - half * 2i64 == 0i64) { half * 60i64 } else { half }
    }

    let unflagSigned64(n: Int64): Int64 {
      let half = n / 2i64 orelse panic();
      if (n - half * 2i64 == 0i64) { unzigzag64(half) * 60i64 } else { unzigzag64(half) }
    }

## ZonedDateTime

An instant in a zone, with the date-time, offset, and abbreviation
seen there: `2026-03-08T03:30:00-04:00[America/New_York]`, as RFC 9557
writes it.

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

      /** With the offset as digits, even for UTC (`+00:00`), and the zone's id in brackets. */
      public toString(): String {
        "${plainDateTimeText(dateTime.date, dateTime.time, defaultOptions)}${offsetText(offset.seconds, false)}[${zone.id}]"
      }
    }

## Tests

A zone by id, or a test fails.

    let zone(id: String): TimeZone { TimeZone.fromId(id) orelse panic() }
    let utcInstant(text: String): Instant { parseInstant(text) orelse panic() }
    let wall(text: String): PlainDateTime { parsePlainDateTime(text) orelse panic() }
    let zoned(i: Instant, z: TimeZone): String { (new ZonedDateTime(i, z) orelse panic()).toString() }
    let at(z: TimeZone, text: String, d: Disambiguation): String {
      do { zoned(z.instantOf(wall(text), d), z) } catch (e) { e.message }
    }
    let possible(z: TimeZone, text: String): String {
      let out = new StringBuilder();
      for (let i of z.possibleInstants(wall(text)) orelse panic()) {
        if (out.toString() != "") { out.append(" "); }
        out.append(i.toString());
      }
      out.toString()
    }

Ids are the tz database's, links included, and match exactly.

    test("time zone ids") {
      let ids = TimeZone.availableIds();
      assert(ids.length == 598) { ids.length.toString() };
      assert(ids[0] == "Africa/Abidjan" && ids[ids.length - 1] == "Zulu");
      assert(tzVersion == "2026f");
      assert(zone("America/New_York").id == "America/New_York");
      assert(zone("US/Eastern").id == "US/Eastern");
      assert(message { try TimeZone.fromId("Mars/Olympus_Mons") } == "unknown time zone: Mars/Olympus_Mons");
      assert(message { try TimeZone.fromId("america/new_york") } == "unknown time zone: america/new_york");
      assert(message { try TimeZone.fromId("") } == "unknown time zone: ");
      let a = utcInstant("2026-07-04T16:00:00Z");
      assert(zoned(a, zone("US/Eastern")) == "2026-07-04T12:00:00-04:00[US/Eastern]");
      assert(zoned(a, zone("UTC")) == "2026-07-04T16:00:00+00:00[UTC]");
      assert(zoned(a, zone("Asia/Calcutta")) == "2026-07-04T21:30:00+05:30[Asia/Calcutta]");
    }

Instants to wall times: New York's offsets and abbreviations through a
year, at the very transitions; before its first, local mean time; and
past its last listed one, its rule, to the end of the range.

    test("instants in New York") {
      let ny = zone("America/New_York");
      let cases = [
        "2026-03-08T06:59:59Z", "2026-03-08T01:59:59-05:00[America/New_York]", "EST",
        "2026-03-08T07:00:00Z", "2026-03-08T03:00:00-04:00[America/New_York]", "EDT",
        "2026-11-01T05:59:59Z", "2026-11-01T01:59:59-04:00[America/New_York]", "EDT",
        "2026-11-01T06:00:00Z", "2026-11-01T01:00:00-05:00[America/New_York]", "EST",
        "1883-11-18T16:59:59Z", "1883-11-18T12:03:57-04:56:02[America/New_York]", "LMT",
        "1883-11-18T17:00:00Z", "1883-11-18T12:00:00-05:00[America/New_York]", "EST",
        "1800-01-01T00:00:00Z", "1799-12-31T19:03:58-04:56:02[America/New_York]", "LMT",
        "-13800000000-01-01T00:00:00Z", "-13800000001-12-31T19:03:58-04:56:02[America/New_York]", "LMT",
        "2500-07-01T12:00:00Z", "2500-07-01T08:00:00-04:00[America/New_York]", "EDT",
        "+100000000000-07-01T12:00:00Z", "+100000000000-07-01T08:00:00-04:00[America/New_York]", "EDT",
        "+100000000000-12-31T23:59:59.999999999Z", "+100000000000-12-31T18:59:59.999999999-05:00[America/New_York]", "EST",
      ];
      for (var k = 0; k < cases.length; k += 3) {
        let i = utcInstant(cases[k]);
        let z = new ZonedDateTime(i, ny) orelse panic();
        assert(z.toString() == cases[k + 1]) { z.toString() };
        assert(z.abbreviation == cases[k + 2]) { z.abbreviation };
        assert(z.offset.equals(ny.offsetAt(i)) && ny.abbreviationAt(i) == z.abbreviation);
        assert(z.instant.equals(i) && z.zone.id == "America/New_York");
        assert((z.toOffsetDateTime().toInstant() orelse panic()).equals(i));
      }
      let tokyo = zone("Asia/Tokyo");
      let last = utcInstant("+100000000000-12-31T23:59:59Z");
      assert(message { try new ZonedDateTime(last, tokyo) } == "date out of range: years -100000000000 to 100000000000");
      let first = utcInstant("-100000000000-01-01T00:00:00Z");
      assert(message { try new ZonedDateTime(first, ny) } == "date out of range: years -100000000000 to 100000000000");
      assert(zoned(first, tokyo) == "-100000000000-01-01T09:18:59+09:18:59[Asia/Tokyo]");
    }

Wall times to instants: New York's spring gap and autumn overlap, with
each disambiguation.

    test("gaps and overlaps in New York") {
      let ny = zone("America/New_York");
      let gap = "2026-03-08T02:30:00";
      assert(possible(ny, gap) == "");
      assert(at(ny, gap, Disambiguation.compatible) == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert(at(ny, gap, Disambiguation.earlier) == "2026-03-08T01:30:00-05:00[America/New_York]");
      assert(at(ny, gap, Disambiguation.later) == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert(at(ny, gap, Disambiguation.reject) == "local time skipped in America/New_York: 2026-03-08T02:30:00");
      let overlap = "2026-11-01T01:30:00";
      assert(possible(ny, overlap) == "2026-11-01T05:30:00Z 2026-11-01T06:30:00Z");
      assert(at(ny, overlap, Disambiguation.compatible) == "2026-11-01T01:30:00-04:00[America/New_York]");
      assert(at(ny, overlap, Disambiguation.earlier) == "2026-11-01T01:30:00-04:00[America/New_York]");
      assert(at(ny, overlap, Disambiguation.later) == "2026-11-01T01:30:00-05:00[America/New_York]");
      assert(at(ny, overlap, Disambiguation.reject) == "local time repeated in America/New_York: 2026-11-01T01:30:00");
      // The edges: the last second before the gap, the first after, and the overlap's.
      assert(possible(ny, "2026-03-08T01:59:59") == "2026-03-08T06:59:59Z");
      assert(possible(ny, "2026-03-08T02:00:00") == "");
      assert(possible(ny, "2026-03-08T02:59:59.999999999") == "");
      assert(possible(ny, "2026-03-08T03:00:00") == "2026-03-08T07:00:00Z");
      assert(possible(ny, "2026-11-01T00:59:59") == "2026-11-01T04:59:59Z");
      assert(possible(ny, "2026-11-01T01:00:00") == "2026-11-01T05:00:00Z 2026-11-01T06:00:00Z");
      assert(possible(ny, "2026-11-01T01:59:59.5") == "2026-11-01T05:59:59.5Z 2026-11-01T06:59:59.5Z");
      assert(possible(ny, "2026-11-01T02:00:00") == "2026-11-01T07:00:00Z");
      assert(at(ny, "2026-07-04T12:00:00", Disambiguation.reject) == "2026-07-04T12:00:00-04:00[America/New_York]");
      // Far ahead, by the rule.
      assert(possible(ny, "+099999999999-03-14T02:30:00") == "");
      assert(at(ny, "+099999999999-03-14T02:30:00", Disambiguation.compatible) == "+99999999999-03-14T03:30:00-04:00[America/New_York]");
      assert(at(ny, "+099999999999-11-07T01:30:00", Disambiguation.later) == "+99999999999-11-07T01:30:00-05:00[America/New_York]");
    }

Europe/London's summer time, Lord Howe Island's half-hour daylight
time, Casablanca's months at +00 for Ramadan, and Dublin's negative
daylight time, where winter's GMT is the daylight time and summer's
IST the standard: the same instants as London, with its own names.

    test("gaps and overlaps elsewhere") {
      let london = zone("Europe/London");
      assert(zoned(utcInstant("2026-07-01T12:00:00Z"), london) == "2026-07-01T13:00:00+01:00[Europe/London]");
      assert(at(london, "2026-03-29T01:30:00", Disambiguation.earlier) == "2026-03-29T00:30:00+00:00[Europe/London]");
      assert(at(london, "2026-03-29T01:30:00", Disambiguation.compatible) == "2026-03-29T02:30:00+01:00[Europe/London]");
      assert(possible(london, "2026-10-25T01:30:00") == "2026-10-25T00:30:00Z 2026-10-25T01:30:00Z");
      assert(zoned(utcInstant("1800-01-01T00:00:00Z"), london) == "1799-12-31T23:58:45-00:01:15[Europe/London]");

      let lordHowe = zone("Australia/Lord_Howe");
      assert(possible(lordHowe, "2026-10-04T02:15:00") == "");
      assert(at(lordHowe, "2026-10-04T02:15:00", Disambiguation.earlier) == "2026-10-04T01:45:00+10:30[Australia/Lord_Howe]");
      assert(at(lordHowe, "2026-10-04T02:15:00", Disambiguation.later) == "2026-10-04T02:45:00+11:00[Australia/Lord_Howe]");
      assert(possible(lordHowe, "2026-04-05T01:45:00") == "2026-04-04T14:45:00Z 2026-04-04T15:15:00Z");
      assert(at(lordHowe, "2026-04-05T01:45:00", Disambiguation.later) == "2026-04-05T01:45:00+10:30[Australia/Lord_Howe]");
      assert(possible(lordHowe, "2026-04-05T02:00:00") == "2026-04-04T15:30:00Z");
      let lhNoon = utcInstant("2026-01-01T01:00:00Z");
      assert((new ZonedDateTime(lhNoon, lordHowe) orelse panic()).abbreviation == "+11");
      assert(lordHowe.abbreviationAt(utcInstant("2026-07-01T01:00:00Z")) == "+1030");

      let casablanca = zone("Africa/Casablanca");
      assert(zoned(utcInstant("2026-01-15T12:00:00Z"), casablanca) == "2026-01-15T13:00:00+01:00[Africa/Casablanca]");
      assert(zoned(utcInstant("2026-03-01T12:00:00Z"), casablanca) == "2026-03-01T12:00:00+00:00[Africa/Casablanca]");
      assert(possible(casablanca, "2026-02-15T02:30:00") == "2026-02-15T01:30:00Z 2026-02-15T02:30:00Z");
      assert(possible(casablanca, "2026-03-22T02:30:00") == "");
      assert(at(casablanca, "2026-03-22T02:30:00", Disambiguation.compatible) == "2026-03-22T03:30:00+01:00[Africa/Casablanca]");

      let dublin = zone("Europe/Dublin");
      let summer = utcInstant("2026-07-01T12:00:00Z");
      let winter = utcInstant("2026-01-15T12:00:00Z");
      assert(zoned(summer, dublin) == "2026-07-01T13:00:00+01:00[Europe/Dublin]" && dublin.abbreviationAt(summer) == "IST");
      assert(zoned(winter, dublin) == "2026-01-15T12:00:00+00:00[Europe/Dublin]" && dublin.abbreviationAt(winter) == "GMT");
      assert(at(dublin, "2026-03-29T01:30:00", Disambiguation.compatible) == "2026-03-29T02:30:00+01:00[Europe/Dublin]");
      assert(at(dublin, "2026-10-25T01:30:00", Disambiguation.later) == "2026-10-25T01:30:00+00:00[Europe/Dublin]");
      // By the rule, far ahead.
      assert(dublin.abbreviationAt(utcInstant("2500-07-01T12:00:00Z")) == "IST");
      assert(dublin.abbreviationAt(utcInstant("2500-01-15T12:00:00Z")) == "GMT");
      assert(dublin.offsetAt(utcInstant("+090000000000-01-15T12:00:00Z")).seconds == 0);
    }

Samoa moved west of the date line at the end of 2011, skipping
December 30th: the whole day is a gap.

    test("Samoa's skipped day") {
      let apia = zone("Pacific/Apia");
      assert(zoned(utcInstant("2011-12-30T09:59:59Z"), apia) == "2011-12-29T23:59:59-10:00[Pacific/Apia]");
      assert(zoned(utcInstant("2011-12-30T10:00:00Z"), apia) == "2011-12-31T00:00:00+14:00[Pacific/Apia]");
      for (let t of ["2011-12-30T00:00:00", "2011-12-30T12:00:00", "2011-12-30T23:59:59.999999999"]) {
        assert(possible(apia, t) == "") { t };
      }
      assert(at(apia, "2011-12-30T12:00:00", Disambiguation.earlier) == "2011-12-29T12:00:00-10:00[Pacific/Apia]");
      assert(at(apia, "2011-12-30T12:00:00", Disambiguation.later) == "2011-12-31T12:00:00+14:00[Pacific/Apia]");
      assert(at(apia, "2011-12-30T12:00:00", Disambiguation.reject) == "local time skipped in Pacific/Apia: 2011-12-30T12:00:00");
      assert(possible(apia, "2011-12-31T00:00:00") == "2011-12-30T10:00:00Z");
    }

Fixed offsets, with no transitions.

    test("fixed-offset zones") {
      let india = TimeZone.fromOffset(UtcOffset.fromHours(5, 30) orelse panic());
      assert(india.id == "+05:30");
      let i = utcInstant("2026-12-31T20:00:00Z");
      assert(zoned(i, india) == "2027-01-01T01:30:00+05:30[+05:30]");
      assert(india.abbreviationAt(i) == "+05:30");
      assert(possible(india, "2027-01-01T01:30:00") == "2026-12-31T20:00:00Z");
      assert(zoned(i, TimeZone.fromOffset(UtcOffset.utc)) == "2026-12-31T20:00:00+00:00[+00:00]");
    }

Instants and date-times convert to zoned date-times directly.

    test("to zoned date-times") {
      let ny = zone("America/New_York");
      let i = utcInstant("2026-12-31T17:00:00Z");
      assert((i.toZonedDateTime(ny) orelse panic()).toString() == "2026-12-31T12:00:00-05:00[America/New_York]");
      let dt = PlainDateTime.fromFields(2026, 3, 8, 2, 30) orelse panic();
      assert((dt.atZone(ny) orelse panic()).toString() == "2026-03-08T03:30:00-04:00[America/New_York]");
      assert((dt.atZone(ny, Disambiguation.earlier) orelse panic()).toString() == "2026-03-08T01:30:00-05:00[America/New_York]");
      assert(message { try dt.atZone(ny, Disambiguation.reject) } == "local time skipped in America/New_York: 2026-03-08T02:30:00");
    }

### The oracle's cases

[The oracle](tzdb-oracle.temper.md)'s cases are packed as the data is:
per zone, the instants (each a zigzagged step from the one before, its
flagged offset, and its abbreviation's index), then the wall times
(each a step, how many instants it has, the flagged offset of the
earlier, and the later's less the earlier's). Each case checks the
zoned date-time, every disambiguation, and the possible instants.

    class OracleReport {
      public var failures: Int = 0;
      public out: StringBuilder = new StringBuilder();

      public fail(line: String): Void {
        failures += 1;
        if (failures <= 20) { out.append(line); out.append("\n"); }
      }

      public get text(): String { "${failures.toString()} failures:\n${out.toString()}" }
    }

    let checkZoneCases(id: String, cases: String, abbreviations: List<String>, report: OracleReport): Void {
      let z = do { TimeZone.fromId(id) } catch (e) { report.fail(e.message); return; };
      let r = new Digits(cases);
      var t = 0i64;
      let instants = readSmall(r);
      for (var k = 0; k < instants; k += 1) {
        t += unzigzag64(readLarge(r));
        let offset = unflagSigned(readSmall(r));
        let abbreviation = abbreviations[readSmall(r)];
        let i = new Instant(t) orelse panic();
        let got = do { new ZonedDateTime(i, z) } catch (e) { report.fail("${id} ${t.toString()}: ${e.message}"); continue; };
        if (got.offset.seconds != offset || got.abbreviation != abbreviation) {
          report.fail("${id} at ${i.toString()}: ${got.offset.toString()} ${got.abbreviation}, not ${offset.toString()} ${abbreviation}");
        }
      }
      var w = 0i64;
      let walls = readSmall(r);
      for (var k = 0; k < walls; k += 1) {
        w += unzigzag64(readLarge(r));
        let count = readSmall(r);
        let earlier = w - unflagSigned(readSmall(r)).toInt64();
        let later = earlier - unflagSigned(readSmall(r)).toInt64();
        let dt = ((new Instant(w) orelse panic()).toOffsetDateTime(UtcOffset.utc) orelse panic()).dateTime;
        let label = "${id} at ${dt.toString()}";
        let options = z.possibleInstants(dt) orelse panic();
        let wanted: List<Int64> = if (count == 0) { [] } else if (count == 1) { [earlier] } else { [earlier, later] };
        var same = options.length == wanted.length;
        for (var j = 0; same && j < options.length; j += 1) { same = options[j].seconds == wanted[j]; }
        if (!same) { report.fail("${label}: ${options.length.toString()} instants, not ${count.toString()}"); continue; }
        let compatible = if (count == 0) { later } else { earlier };
        if ((z.instantOf(dt) orelse panic()).seconds != compatible) { report.fail("${label}: compatible"); }
        if (count != 1) {
          if ((z.instantOf(dt, Disambiguation.earlier) orelse panic()).seconds != earlier) { report.fail("${label}: earlier"); }
          if ((z.instantOf(dt, Disambiguation.later) orelse panic()).seconds != later) { report.fail("${label}: later"); }
          let rejected = do { z.instantOf(dt, Disambiguation.reject); false } catch (e) { true };
          if (!rejected) { report.fail("${label}: not rejected"); }
        }
      }
    }

    let checkLinkCases(id: String, cases: String, abbreviations: List<String>, probes: List<Int64>, report: OracleReport): Void {
      let z = do { TimeZone.fromId(id) } catch (e) { report.fail(e.message); return; };
      let r = new Digits(cases);
      for (let t of probes) {
        let offset = unflagSigned(readSmall(r));
        let abbreviation = abbreviations[readSmall(r)];
        let i = new Instant(t) orelse panic();
        if (z.offsetAt(i).seconds != offset || z.abbreviationAt(i) != abbreviation) {
          report.fail("${id} at ${i.toString()}: ${z.offsetAt(i).toString()} ${z.abbreviationAt(i)}");
        }
      }
    }
