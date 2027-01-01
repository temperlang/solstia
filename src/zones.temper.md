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
      private rule: ZoneRule;

      // Takes the rule's encoded text, not a `ZoneRule`: the pinned C#
      // backend makes private constructors public, and a public one can't
      // take an internal type (t300). Once the pin has Temper's #733, this
      // can take the `ZoneRule` itself.
      private constructor(
        id: String, offsets: List<Int>, abbreviations: List<String>, times: List<Int64>, types: List<Int>, rule: String,
      ) {
        this.id = id;
        this.offsets = offsets;
        this.abbreviations = abbreviations;
        this.times = times;
        this.types = types;
        this.rule = ZoneRule.read(new Digits(rule), offsets);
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
        new TimeZone(id, offsets.toList(), abbreviations.toList(), times.toList(), types.toList(), r.text.slice(r.at, r.text.end))
      }

      /** A zone always at `offset`, whose id and abbreviation are the offset's text. */
      public static fromOffset(offset: UtcOffset): TimeZone {
        // `BA`: standard type 0, no daylight time.
        new TimeZone(offset.toString(), [offset.seconds], [offset.toString()], [], [], "BA")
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

## Transitions

      /** The first instant after `instant` at which the offset here changes, or null if it never does again. */
      public nextTransition(instant: Instant): Instant? {
        let s = instant.seconds;
        let n = times.length;
        // The listed transitions after it, then the rule's after the last.
        var lo = 0;
        var hi = n;
        while (lo < hi) {
          let mid = (lo + hi) / 2;
          if (times[mid] <= s) { lo = mid + 1; } else { hi = mid; }
        }
        for (var k = lo; k < n; k += 1) {
          if (changesAt(times[k])) { return new Instant(times[k]) orelse panic(); }
        }
        let floor = if (n > 0) { times[n - 1] } else { minInstantSeconds - 1i64 };
        let after = if (floor > s) { floor } else { s };
        if (n > 0 && floor + 1i64 > s && changesAt(floor + 1i64)) { return new Instant(floor + 1i64) orelse panic(); }
        let year = utcYear(after);
        for (var y = year; y <= year + 2i64 && y <= maxYear; y += 1i64) {
          for (let t of rule.changesIn(y)) {
            if (t > after && t <= maxInstantSeconds && changesAt(t)) { return new Instant(t) orelse panic(); }
          }
        }
        null
      }

      /** The last instant before `instant` at which the offset here changed, or null if it never did. */
      public previousTransition(instant: Instant): Instant? {
        // The last whole second before the instant.
        let limit = if (instant.nanos > 0) { instant.seconds } else { instant.seconds - 1i64 };
        let n = times.length;
        let floor = if (n > 0) { times[n - 1] } else { minInstantSeconds - 1i64 };
        if (limit > floor) {
          let year = utcYear(limit);
          for (var y = year; y >= year - 2i64 && y >= minYear; y -= 1i64) {
            let changes = rule.changesIn(y);
            for (var k = changes.length - 1; k >= 0; k -= 1) {
              let t = changes[k];
              if (t <= limit && t > floor && t >= minInstantSeconds && changesAt(t)) { return new Instant(t) orelse panic(); }
            }
          }
          if (n > 0 && floor + 1i64 <= limit && changesAt(floor + 1i64)) { return new Instant(floor + 1i64) orelse panic(); }
        }
        // The listed transitions at or before the limit.
        var lo = 0;
        var hi = n;
        while (lo < hi) {
          let mid = (lo + hi) / 2;
          if (times[mid] <= limit) { lo = mid + 1; } else { hi = mid; }
        }
        for (var k = lo - 1; k >= 0; k -= 1) {
          if (changesAt(times[k])) { return new Instant(times[k]) orelse panic(); }
        }
        null
      }

      private changesAt(seconds: Int64): Boolean { offsets[typeAt(seconds)] != offsets[typeAt(seconds - 1i64)] }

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
        if (n == 0 || seconds > times[n - 1]) { return rule.typeAt(seconds); }
        var lo = 0;
        var hi = n - 1;
        while (lo < hi) {
          let mid = (lo + hi + 1) / 2;
          if (times[mid] <= seconds) { lo = mid; } else { hi = mid - 1; }
        }
        types[lo]
      }
    }

## The rule for the future

After a zone's last listed transition, the tz database's POSIX rule:
a standard type, and, with daylight time, its type and when it starts
and ends each year, each a day (POSIX's `Mm.w.d`, packed as
`(m - 1) * 35 + (w - 1) * 7 + d`) and a local time in seconds.

    class ZoneRule {
      private standard: Int;
      private standardOffset: Int;
      // -1 without daylight time.
      private daylight: Int;
      private daylightOffset: Int;
      private startDay: Int;
      private startTime: Int;
      private endDay: Int;
      private endTime: Int;

      private constructor(
        standard: Int, standardOffset: Int, daylight: Int, daylightOffset: Int,
        startDay: Int, startTime: Int, endDay: Int, endTime: Int,
      ) {
        this.standard = standard;
        this.standardOffset = standardOffset;
        this.daylight = daylight;
        this.daylightOffset = daylightOffset;
        this.startDay = startDay;
        this.startTime = startTime;
        this.endDay = endDay;
        this.endTime = endTime;
      }

      /** Always the type `standard`, at `offset`. */
      public static fixed(standard: Int, offset: Int): ZoneRule {
        new ZoneRule(standard, offset, -1, offset, 0, 0, 0, 0)
      }

      /** The rule in a zone's data, whose types have these `offsets`. */
      public static read(r: Digits, offsets: List<Int>): ZoneRule {
        let standard = readSmall(r) - 1;
        let daylight = readSmall(r) - 1;
        if (daylight < 0) { return ZoneRule.fixed(standard, offsets[standard]); }
        let startDay = readSmall(r);
        let startTime = unflagSigned(readSmall(r));
        let endDay = readSmall(r);
        new ZoneRule(standard, offsets[standard], daylight, offsets[daylight], startDay, startTime, endDay, unflagSigned(readSmall(r)))
      }

Daylight time by the rule, in the instant's year in UTC, as Python's
`zoneinfo` counts: it starts at its local standard time and ends at
its local daylight time. Where it ends before it starts in the year
(the southern hemisphere's summers, and Dublin's winters), it's
daylight time outside the span between.

      public typeAt(seconds: Int64): Int {
        if (daylight < 0) { return standard; }
        let year = utcYear(seconds);
        let start = startOf(year);
        let end = endOf(year);
        let isDaylight = if (start < end) {
          start <= seconds && seconds < end
        } else {
          !(end <= seconds && seconds < start)
        };
        if (isDaylight) { daylight } else { standard }
      }

Where `typeAt` may change in a year: daylight time's start and end,
and, since each year is read by itself, the year's first second; in
order, each once.

      public changesIn(year: Int64): List<Int64> {
        if (daylight < 0) { return []; }
        let first = daysFromCivil(year, 1, 1) * secondsPerDay64;
        let next = daysFromCivil(year + 1i64, 1, 1) * secondsPerDay64;
        let a = startOf(year);
        let b = endOf(year);
        let earlier = if (a < b) { a } else { b };
        let later = if (a < b) { b } else { a };
        let out = new ListBuilder<Int64>();
        out.add(first);
        if (earlier > first && earlier < next) { out.add(earlier); }
        if (later > earlier && later > first && later < next) { out.add(later); }
        out.toList()
      }

      private startOf(year: Int64): Int64 { ruleSeconds(year, startDay, startTime) - standardOffset.toInt64() }
      private endOf(year: Int64): Int64 { ruleSeconds(year, endDay, endTime) - daylightOffset.toInt64() }
    }

The year in UTC of a time in seconds, which may be a day outside the
instant range.

    let utcYear(seconds: Int64): Int64 {
      let clamped = if (seconds < minInstantSeconds) {
        minInstantSeconds
      } else if (seconds > maxInstantSeconds) {
        maxInstantSeconds
      } else {
        seconds
      };
      (dateOfEpochDay(floorDivide64(clamped, secondsPerDay64)) orelse panic()).year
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

### Reading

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

### Transitions

    let transitionAfter(z: TimeZone, text: String): String {
      let t = z.nextTransition(utcInstant(text));
      if (t == null) { "none" } else { t.toString() }
    }
    let transitionBefore(z: TimeZone, text: String): String {
      let t = z.previousTransition(utcInstant(text));
      if (t == null) { "none" } else { t.toString() }
    }

Expected values from Python's `zoneinfo`, but for the far future, from
the rule.

    test("transitions") {
      let ny = zone("America/New_York");
      assert(transitionAfter(ny, "2026-01-01T00:00:00Z") == "2026-03-08T07:00:00Z");
      assert(transitionBefore(ny, "2026-01-01T00:00:00Z") == "2025-11-02T06:00:00Z");
      assert(transitionAfter(ny, "2026-03-08T07:00:00Z") == "2026-11-01T06:00:00Z");
      assert(transitionBefore(ny, "2026-03-08T07:00:00Z") == "2025-11-02T06:00:00Z");
      assert(transitionBefore(ny, "2026-03-08T07:00:00.000000001Z") == "2026-03-08T07:00:00Z");
      assert(transitionAfter(ny, "2026-03-08T06:59:59.999999999Z") == "2026-03-08T07:00:00Z");
      // EWT to EPT, in 1945, changed only the abbreviation.
      assert(transitionAfter(ny, "1945-08-01T00:00:00Z") == "1945-09-30T06:00:00Z");
      assert(transitionBefore(ny, "1945-08-01T00:00:00Z") == "1942-02-09T07:00:00Z");
      assert(transitionAfter(ny, "1800-01-01T00:00:00Z") == "1883-11-18T17:00:00Z");
      assert(transitionBefore(ny, "1800-01-01T00:00:00Z") == "none");
      assert(transitionBefore(ny, "1883-11-18T17:00:00Z") == "none");
      assert(transitionAfter(ny, "+99999999999-01-01T00:00:00Z") == "+99999999999-03-14T07:00:00Z");
      assert(transitionBefore(ny, "+99999999999-01-01T00:00:00Z") == "+99999999998-11-01T06:00:00Z");
      assert(transitionAfter(ny, "+100000000000-11-20T00:00:00Z") == "none");
      assert(transitionBefore(ny, "+100000000000-12-31T23:59:59.999999999Z") == "+100000000000-11-05T06:00:00Z");
      assert(transitionBefore(ny, "-100000000000-01-01T00:00:00Z") == "none");
      let sydney = zone("Australia/Sydney");
      assert(transitionAfter(sydney, "2026-12-31T00:00:00Z") == "2027-04-03T16:00:00Z");
      assert(transitionBefore(sydney, "2027-01-01T00:00:00Z") == "2026-10-03T16:00:00Z");
      let lordHowe = zone("Australia/Lord_Howe");
      assert(transitionAfter(lordHowe, "2026-01-01T00:00:00Z") == "2026-04-04T15:00:00Z");
      assert(transitionBefore(lordHowe, "2026-01-01T00:00:00Z") == "2025-10-04T15:30:00Z");
      let dublin = zone("Europe/Dublin");
      assert(transitionAfter(dublin, "2026-01-01T00:00:00Z") == "2026-03-29T01:00:00Z");
      assert(transitionBefore(dublin, "2026-01-01T00:00:00Z") == "2025-10-26T01:00:00Z");
      let apia = zone("Pacific/Apia");
      assert(transitionAfter(apia, "2011-12-29T00:00:00Z") == "2011-12-30T10:00:00Z");
      assert(transitionBefore(apia, "2011-12-29T00:00:00Z") == "2011-09-24T14:00:00Z");
      let tokyo = zone("Asia/Tokyo");
      assert(transitionAfter(tokyo, "2026-01-01T00:00:00Z") == "none");
      assert(transitionBefore(tokyo, "2026-01-01T00:00:00Z") == "1951-09-08T15:00:00Z");
      for (let z of [zone("UTC"), TimeZone.fromOffset(UtcOffset.fromHours(5, 30) orelse panic())]) {
        assert(transitionAfter(z, "2026-01-01T00:00:00Z") == "none" && transitionBefore(z, "2026-01-01T00:00:00Z") == "none");
      }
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
      let times = new ListBuilder<Int64>();
      let offsets = new ListBuilder<Int>();
      for (var k = 0; k < instants; k += 1) {
        t += unzigzag64(readLarge(r));
        let offset = unflagSigned(readSmall(r));
        let abbreviation = abbreviations[readSmall(r)];
        times.add(t);
        offsets.add(offset);
        let i = new Instant(t) orelse panic();
        let got = do { new ZonedDateTime(i, z) } catch (e) { report.fail("${id} ${t.toString()}: ${e.message}"); continue; };
        if (got.offset.seconds != offset || got.abbreviation != abbreviation) {
          report.fail("${id} at ${i.toString()}: ${got.offset.toString()} ${got.abbreviation}, not ${offset.toString()} ${abbreviation}");
        }
      }
      checkTransitions(id, z, times.toList(), offsets.toList(), report);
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

The instant cases have every change of offset or abbreviation before
2041 a second before and at it, so there each case's next and previous
transitions are the changes of offset among the cases; elsewhere, each
change found is the next one a second before and the previous one just
after.

    let checkTransitions(id: String, z: TimeZone, times: List<Int64>, offsets: List<Int>, report: OracleReport): Void {
      let complete = 2240611200i64; // 2041-01-01T00:00:00Z
      let changes = new ListBuilder<Int64>();
      for (var k = 1; k < times.length; k += 1) {
        if (times[k] == times[k - 1] + 1i64 && offsets[k] != offsets[k - 1]) { changes.add(times[k]); }
      }
      let found = changes.toList();
      for (let c of found) {
        let after = z.nextTransition(new Instant(c - 1i64) orelse panic());
        if (after == null || after.seconds != c || after.nanos != 0) { report.fail("${id}: no transition after ${(c - 1i64).toString()}"); }
        let before = z.previousTransition(new Instant(c, 1) orelse panic());
        if (before == null || before.seconds != c || before.nanos != 0) { report.fail("${id}: no transition before ${c.toString()}.000000001"); }
      }
      var j = 0;
      for (let t of times) {
        if (t >= complete) { break; }
        while (j < found.length && found[j] <= t) { j += 1; }
        let i = new Instant(t) orelse panic();
        let after = z.nextTransition(i);
        let wanted = if (j < found.length && found[j] < complete) { found[j] } else { complete };
        let ok = if (wanted < complete) {
          after != null && after.seconds == wanted
        } else {
          after == null || after.seconds >= complete
        };
        if (!ok) { report.fail("${id}: transition after ${i.toString()}"); }
        let p = if (j > 0 && found[j - 1] == t) { j - 2 } else { j - 1 };
        let before = z.previousTransition(i);
        let okBefore = if (p >= 0) { before != null && before.seconds == found[p] } else { before == null };
        if (!okBefore) { report.fail("${id}: transition before ${i.toString()}"); }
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
