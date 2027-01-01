# Text

RFC 3339 and ISO 8601 text for each value type, both ways. Each
type's `toString()` and JSON are its text in the extended form with as
many fraction digits as it needs; `format…` functions take
`TextOptions` for the basic form and a fixed number of digits.

## What's read

Every parser reads one whole value: no spaces around it, and nothing
after it.

- **Dates:** extended `1985-04-12` or basic `19850412`, years `0000`
  to `9999` in four digits; other years, to ±100,000,000,000, in
  ISO 8601's expanded form, a sign and 6 to 12 digits:
  `+010000-01-01`, `-000044-03-15`, `-0000440315`. The sign also reads
  with years 0 to 9999 (`+002026-12-31`), but `-000000` is an error,
  as in JS Temporal; java.time's `+10000` and `-0001` aren't read.
  Years are astronomical: 0 is 1 BCE (see [the calendar](calendar.temper.md)).
- **Times:** extended `23:20`, `23:20:50`, or `23:20:50.52`, or basic
  `2320`, `232050`, or `232050.52`: seconds may be left out (they're
  0), and hours alone aren't read. A fraction has `.` or `,` and 1 to 9
  digits. A plain time may start with `T` or `t`.
- **Leap seconds:** second 60, which RFC 3339 allows, reads as second
  59, with its fraction, as JS Temporal and java.time read it, since
  Solstia's instants count no leap seconds; text never has 60 back.
- **Date-times:** a date, `T`, `t`, or a space (RFC 3339 allows them
  all), and a time. The date's form, extended or basic, is the time's
  and the offset's too, as ISO 8601 asks.
- **Offsets:** `Z` or `z` (UTC), or a sign and hours, `+05`, then
  minutes, `+05:30` (basic `+0530`), and maybe seconds, `+00:19:32`
  (basic `+001932`), up to 23:59:59 either way. `-00:00`, RFC 3339's
  "UTC, local offset unknown", reads as UTC: the unknown isn't kept.
- **Durations:** a sign or none, `P`, `T`, and then hours, minutes, and
  seconds, each a number and its letter, in that order, each at most
  once: `PT1H30M`, `PT36H`, `-PT0.5S`. Only seconds take a fraction
  (`.` or `,`, 1 to 9 digits). Years, months, weeks, and days aren't
  durations (a day isn't always 24 hours), so `P1D` is an error.

- **Zoned date-times:** RFC 9557's, a date-time and offset as above
  with a zone in brackets, are in
  [zoned date-times](zoned.temper.md#reading).

Errors are `InvalidTimeText`s: a message with the position, in code
points, where reading stopped.

## Options

`basic` writes ISO 8601's basic form, with no `-` or `:`
(`19850412T232050Z`). `digits` is the fraction's: negative (the
default) for as many as needed, none for whole seconds, or 0 to 9 for
exactly that many, cut toward zero, as JS Temporal's
`fractionalSecondDigits`; past 9 is 9.

    export class TextOptions(
      public basic: Boolean = false,
      public digits: Int = -1,
    ) {}

    let defaultOptions = new TextOptions();

## Parsing

    export let parseInstant(text: String): Instant throws SolstiaError {
      let value = try parseOffsetDateTime(text);
      value.toInstant() orelse throw textError("instant out of range: years -100000000000 to 100000000000", 0)
    }

    export let parseOffsetDateTime(text: String): OffsetDateTime throws SolstiaError {
      let r = new Reader(text);
      let dateTime = try readDateTime(r);
      let offset = try readOffset(r, if (r.basic) { basicForm } else { extendedForm });
      try readEnd(r);
      new OffsetDateTime(dateTime, new UtcOffset(offset) orelse panic())
    }

    export let parsePlainDateTime(text: String): PlainDateTime throws SolstiaError {
      let r = new Reader(text);
      let dateTime = try readDateTime(r);
      if (isOffsetStart(r)) { throw textError("a plain date-time has no offset", r.at); }
      try readEnd(r);
      dateTime
    }

    export let parsePlainDate(text: String): PlainDate throws SolstiaError {
      let r = new Reader(text);
      let date = try readDate(r);
      try readEnd(r);
      date
    }

    export let parsePlainTime(text: String): PlainTime throws SolstiaError {
      let r = new Reader(text);
      if (r.at < r.cps.length && (r.cps[r.at] == char'T' || r.cps[r.at] == char't')) { r.at += 1; }
      let time = try readTime(r, eitherForm);
      if (isOffsetStart(r)) { throw textError("a plain time has no offset", r.at); }
      try readEnd(r);
      time
    }

    export let parseUtcOffset(text: String): UtcOffset throws SolstiaError {
      let r = new Reader(text);
      let offset = try readOffset(r, eitherForm);
      try readEnd(r);
      new UtcOffset(offset) orelse panic()
    }

    export let parseDuration(text: String): Duration throws SolstiaError {
      let r = new Reader(text);
      let c = r.cps;
      let negative = r.at < c.length && c[r.at] == char'-';
      if (r.at < c.length && (negative || c[r.at] == char'+')) { r.at += 1; }
      if (!(r.at < c.length && c[r.at] == char'P')) { throw textError("expected 'P'", r.at); }
      r.at += 1;
      if (!(r.at < c.length && c[r.at] == char'T')) {
        if (r.at < c.length && isDigit(c[r.at])) {
          throw textError("durations have no years, months, weeks, or days", r.at);
        }
        throw textError("expected 'T'", r.at);
      }
      r.at += 1;
      var seconds = 0i64;
      var nanos = 0;
      // Hours are 3, minutes 2, and seconds 1, which must decrease.
      var lastUnit = 4;
      while (r.at < c.length && isDigit(c[r.at]) || lastUnit == 4) {
        let numberStart = r.at;
        if (!(r.at < c.length && isDigit(c[r.at]))) { throw textError("expected digits", r.at); }
        var whole = 0i64;
        var tooBig = false;
        while (r.at < c.length && isDigit(c[r.at])) {
          // Past Int64's end, or near it, is past the range.
          if (whole < 922_337_203_685_477_580i64) { whole = whole * 10i64 + (c[r.at] - char'0').toInt64(); } else { tooBig = true; }
          r.at += 1;
        }
        let fractionStart = r.at;
        let hasFraction = r.at < c.length && (c[r.at] == char'.' || c[r.at] == char',');
        let fraction = if (hasFraction) { try readFraction(r) } else { 0 };
        let unit = if (r.at < c.length) {
          when (c[r.at]) {
            char'H' -> 3;
            char'M' -> 2;
            char'S' -> 1;
            else -> 0;
          }
        } else {
          0
        };
        if (unit == 0) { throw textError("expected 'H', 'M', or 'S'", r.at); }
        if (hasFraction && unit != 1) { throw textError("only seconds take a fraction", fractionStart); }
        if (unit >= lastUnit) { throw textError("expected hours, minutes, then seconds, each at most once", numberStart); }
        lastUnit = unit;
        r.at += 1;
        let perUnit = if (unit == 3) { 3600i64 } else if (unit == 2) { 60i64 } else { 1i64 };
        if (tooBig || whole > (maxDurationSeconds - seconds) / perUnit orelse panic()) { throw durationTextRange(); }
        seconds += whole * perUnit;
        nanos = fraction;
      }
      try readEnd(r);
      if (negative) { seconds = -seconds; nanos = -nanos; }
      new Duration(seconds, nanos) orelse throw durationTextRange()
    }

    let durationTextRange(): InvalidTimeText {
      textError("duration out of range: the span of years -100000000000 to 100000000000", 0)
    }

### Reading

A reader keeps the text's code points and where it's reading, and
whether the date it read was in the basic form, for what follows.

    class Reader {
      public cps: List<Int>;
      public var at: Int;
      public var basic: Boolean;

      public constructor(text: String) {
        cps = codePoints(text);
        at = 0;
        basic = false;
      }
    }

    let codePoints(text: String): List<Int> {
      let b = new ListBuilder<Int>();
      var i = String.begin;
      while (text.hasIndex(i)) {
        b.add(text[i]);
        i = text.next(i);
      }
      b.toList()
    }

    let isDigit(c: Int): Boolean { c >= char'0' && c <= char'9' }

    let textError(message: String, position: Int): InvalidTimeText {
      new InvalidTimeText("${message} at ${position.toString()}", position)
    }

    let readEnd(r: Reader): Void throws SolstiaError {
      if (r.at < r.cps.length) { throw textError("unexpected text", r.at); }
    }

Exactly `n` digits, as a number.

    let readDigits(r: Reader, n: Int): Int throws SolstiaError {
      let start = r.at;
      var v = 0;
      for (var k = 0; k < n; k += 1) {
        if (!(r.at < r.cps.length && isDigit(r.cps[r.at]))) {
          throw textError("expected ${n.toString()} digits", start);
        }
        v = v * 10 + r.cps[r.at] - char'0';
        r.at += 1;
      }
      v
    }

A fraction from its `.` or `,`, as nanoseconds.

    let readFraction(r: Reader): Int throws SolstiaError {
      r.at += 1;
      let start = r.at;
      var nanos = 0;
      var count = 0;
      while (r.at < r.cps.length && isDigit(r.cps[r.at])) {
        if (count == 9) { throw textError("at most 9 fraction digits", r.at); }
        nanos = nanos * 10 + r.cps[r.at] - char'0';
        count += 1;
        r.at += 1;
      }
      if (count == 0) { throw textError("expected fraction digits", start); }
      for (var k = count; k < 9; k += 1) { nanos *= 10; }
      nanos
    }

Which form a part must have: the date's, or either, for a time or an
offset alone.

    let eitherForm = 0;
    let extendedForm = 1;
    let basicForm = 2;

    let readDate(r: Reader): PlainDate throws SolstiaError {
      let signed = r.at < r.cps.length && (r.cps[r.at] == char'+' || r.cps[r.at] == char'-');
      let year = if (signed) { try readExpandedYear(r) } else { (try readDigits(r, 4)).toInt64() };
      let extended = r.at < r.cps.length && r.cps[r.at] == char'-';
      r.basic = !extended;
      if (extended) { r.at += 1; }
      let monthStart = r.at;
      let month = try readDigits(r, 2);
      if (month < 1 || month > 12) { throw textError("month out of range: 01 to 12", monthStart); }
      if (extended) { try expect(r, char'-', "'-'"); }
      let dayStart = r.at;
      let day = try readDigits(r, 2);
      let days = daysInMonth(year, month);
      if (day < 1 || day > days) {
        throw textError("day out of range for ${yearText(year)}-${twoDigits(month)}: 01 to ${days.toString()}", dayStart);
      }
      new PlainDate(year, month, day) orelse panic()
    }

A sign and 6 to 12 digits: in the extended form, all the digits before
`-`; in the basic form, all but the month's and day's four.

    let readExpandedYear(r: Reader): Int64 throws SolstiaError {
      let c = r.cps;
      let signAt = r.at;
      let negative = c[r.at] == char'-';
      r.at += 1;
      let start = r.at;
      var end = start;
      while (end < c.length && isDigit(c[end])) { end += 1; }
      let count = if (end < c.length && c[end] == char'-') { end - start } else { end - start - 4 };
      if (count < 6 || count > 12) { throw textError("expected 6 to 12 year digits", start); }
      var year = 0i64;
      while (r.at < start + count) {
        year = year * 10i64 + (c[r.at] - char'0').toInt64();
        r.at += 1;
      }
      if (year > maxYear) { throw textError("year out of range: -100000000000 to +100000000000", signAt); }
      if (negative && year == 0i64) { throw textError("year 0 is 0000 or +000000, not -000000", signAt); }
      if (negative) { -year } else { year }
    }

    let expect(r: Reader, c: Int, name: String): Void throws SolstiaError {
      if (!(r.at < r.cps.length && r.cps[r.at] == c)) { throw textError("expected ${name}", r.at); }
      r.at += 1;
    }

    let readDateTime(r: Reader): PlainDateTime throws SolstiaError {
      let date = try readDate(r);
      let c = r.cps;
      if (!(r.at < c.length && (c[r.at] == char'T' || c[r.at] == char't' || c[r.at] == char' '))) {
        throw textError("expected 'T'", r.at);
      }
      r.at += 1;
      let time = try readTime(r, if (r.basic) { basicForm } else { extendedForm });
      new PlainDateTime(date, time)
    }

Hours and minutes, then maybe seconds and a fraction; second 60 is 59.

    let readTime(r: Reader, form: Int): PlainTime throws SolstiaError {
      let c = r.cps;
      let hourStart = r.at;
      let hour = try readDigits(r, 2);
      if (hour > 23) { throw textError("hour out of range: 00 to 23", hourStart); }
      let extended = if (form == eitherForm) { r.at < c.length && c[r.at] == char':' } else { form == extendedForm };
      if (extended) { try expect(r, char':', "':'"); }
      let minuteStart = r.at;
      let minute = try readDigits(r, 2);
      if (minute > 59) { throw textError("minute out of range: 00 to 59", minuteStart); }
      var second = 0;
      var nanos = 0;
      let hasSeconds = if (extended) {
        r.at < c.length && c[r.at] == char':'
      } else {
        r.at < c.length && isDigit(c[r.at])
      };
      if (hasSeconds) {
        if (extended) { r.at += 1; }
        let secondStart = r.at;
        second = try readDigits(r, 2);
        if (second > 60) { throw textError("second out of range: 00 to 60", secondStart); }
        if (second == 60) { second = 59; }
        if (r.at < c.length && (c[r.at] == char'.' || c[r.at] == char',')) { nanos = try readFraction(r); }
      }
      new PlainTime(hour, minute, second, nanos) orelse panic()
    }

    let isOffsetStart(r: Reader): Boolean {
      if (!(r.at < r.cps.length)) { return false; }
      let c = r.cps[r.at];
      c == char'Z' || c == char'z' || c == char'+' || c == char'-'
    }

`Z`, or a sign and hours, then maybe minutes and seconds: seconds east.

    let readOffset(r: Reader, form: Int): Int throws SolstiaError {
      let c = r.cps;
      if (r.at < c.length && (c[r.at] == char'Z' || c[r.at] == char'z')) {
        r.at += 1;
        return 0;
      }
      if (!(r.at < c.length && (c[r.at] == char'+' || c[r.at] == char'-'))) {
        throw textError("expected an offset or 'Z'", r.at);
      }
      let west = c[r.at] == char'-';
      r.at += 1;
      let hourStart = r.at;
      let hours = try readDigits(r, 2);
      if (hours > 23) { throw textError("offset hours out of range: 00 to 23", hourStart); }
      let colon = r.at < c.length && c[r.at] == char':';
      let digit = r.at < c.length && isDigit(c[r.at]);
      let extended = if (form == eitherForm) { colon } else { form == extendedForm };
      if (extended && digit) { throw textError("expected ':'", r.at); }
      if (!extended && colon) { throw textError("expected 2 digits", r.at); }
      var minutes = 0;
      var seconds = 0;
      if (colon || digit) {
        if (extended) { r.at += 1; }
        let minuteStart = r.at;
        minutes = try readDigits(r, 2);
        if (minutes > 59) { throw textError("offset minutes out of range: 00 to 59", minuteStart); }
        let more = if (extended) { r.at < c.length && c[r.at] == char':' } else { r.at < c.length && isDigit(c[r.at]) };
        if (more) {
          if (extended) { r.at += 1; }
          let secondStart = r.at;
          seconds = try readDigits(r, 2);
          if (seconds > 59) { throw textError("offset seconds out of range: 00 to 59", secondStart); }
        }
      }
      let total = hours * 3600 + minutes * 60 + seconds;
      if (west) { -total } else { total }
    }

## Formatting

    export let formatInstant(instant: Instant, options: TextOptions = defaultOptions): String {
      instantText(instant.seconds, instant.nanos, options)
    }

    export let formatOffsetDateTime(value: OffsetDateTime, options: TextOptions = defaultOptions): String {
      offsetDateTimeText(value.dateTime, value.offset, options)
    }

    export let formatPlainDateTime(value: PlainDateTime, options: TextOptions = defaultOptions): String {
      plainDateTimeText(value.date, value.time, options)
    }

    export let formatPlainDate(date: PlainDate, options: TextOptions = defaultOptions): String {
      plainDateText(date.year, date.month, date.day, options.basic)
    }

    export let formatPlainTime(time: PlainTime, options: TextOptions = defaultOptions): String {
      plainTimeText(time.hour, time.minute, time.second, time.nanosecond, options)
    }

    export let formatUtcOffset(offset: UtcOffset, options: TextOptions = defaultOptions): String {
      offsetText(offset.seconds, options.basic)
    }

    export let formatDuration(duration: Duration): String { durationText(duration.seconds, duration.nanos) }

The same from each value's fields, which `toString` uses: in Temper's
C++ output, a method that passes `this` can't be `const`, and JSON
adapters' `encodeToJson` must be.

    let instantText(seconds: Int64, nanos: Int, options: TextOptions): String {
      let days = floorDivide64(seconds, secondsPerDay64);
      let secondOfDay = (seconds - days * secondsPerDay64).toInt32() orelse panic();
      let out = new StringBuilder();
      appendDate(out, civilFromDays(days), options.basic);
      out.append("T");
      appendTime(out, secondOfDay / 3600, secondOfDay / 60 % 60, secondOfDay % 60, nanos, options);
      out.append("Z");
      out.toString()
    }

    let offsetDateTimeText(dateTime: PlainDateTime, offset: UtcOffset, options: TextOptions): String {
      let out = new StringBuilder();
      appendDateTime(out, dateTime.date, dateTime.time, options);
      if (offset.seconds == 0) { out.append("Z"); } else { appendOffset(out, offset.seconds, options.basic); }
      out.toString()
    }

    let plainDateText(year: Int64, month: Int, day: Int, basic: Boolean): String {
      let out = new StringBuilder();
      appendYearMonthDay(out, year, month, day, basic);
      out.toString()
    }

    let plainDateTimeText(date: PlainDate, time: PlainTime, options: TextOptions): String {
      let out = new StringBuilder();
      appendDateTime(out, date, time, options);
      out.toString()
    }

    let plainTimeText(hour: Int, minute: Int, second: Int, nanosecond: Int, options: TextOptions): String {
      let out = new StringBuilder();
      appendTime(out, hour, minute, second, nanosecond, options);
      out.toString()
    }

    let offsetText(seconds: Int, basic: Boolean): String {
      let out = new StringBuilder();
      appendOffset(out, seconds, basic);
      out.toString()
    }

    let durationText(seconds: Int64, nanos: Int): String {
      if (seconds == 0i64 && nanos == 0) { return "PT0S"; }
      let out = new StringBuilder();
      if (seconds < 0i64 || nanos < 0) { out.append("-"); }
      out.append("PT");
      let s = if (seconds < 0i64) { -seconds } else { seconds };
      let n = if (nanos < 0) { -nanos } else { nanos };
      let hours = s / 3600i64 orelse panic();
      let rest = (s - hours * 3600i64).toInt32() orelse panic();
      if (hours > 0i64) { out.append("${hours.toString()}H"); }
      if (rest >= 60) { out.append("${(rest / 60).toString()}M"); }
      if (rest % 60 > 0 || n > 0) {
        out.append((rest % 60).toString());
        appendFraction(out, n, -1);
        out.append("S");
      }
      out.toString()
    }

### Writing

Years 0 to 9999 in four digits, and others in ISO 8601's expanded
form: a sign and at least six digits.

    let yearText(year: Int64): String {
      if (year >= 0i64 && year <= 9999i64) { return fourDigits(year.toInt32() orelse panic()); }
      let digits = (if (year < 0i64) { -year } else { year }).toString();
      let out = new StringBuilder();
      out.append(if (year < 0i64) { "-" } else { "+" });
      for (var i = digits.countBetween(String.begin, digits.end); i < 6; i += 1) { out.append("0"); }
      out.append(digits);
      out.toString()
    }

    let fourDigits(n: Int): String {
      let out = new StringBuilder();
      pad(out, n, 4);
      out.toString()
    }

    let twoDigits(n: Int): String {
      let out = new StringBuilder();
      pad(out, n, 2);
      out.toString()
    }

    let pad(out: StringBuilder, n: Int, width: Int): Void {
      let digits = n.toString();
      for (var i = digits.countBetween(String.begin, digits.end); i < width; i += 1) { out.append("0"); }
      out.append(digits);
    }

    let appendDate(out: StringBuilder, date: PlainDate, basic: Boolean): Void {
      appendYearMonthDay(out, date.year, date.month, date.day, basic);
    }

    let appendYearMonthDay(out: StringBuilder, year: Int64, month: Int, day: Int, basic: Boolean): Void {
      out.append(yearText(year));
      if (!basic) { out.append("-"); }
      pad(out, month, 2);
      if (!basic) { out.append("-"); }
      pad(out, day, 2);
    }

    let appendDateTime(out: StringBuilder, date: PlainDate, time: PlainTime, options: TextOptions): Void {
      appendDate(out, date, options.basic);
      out.append("T");
      appendTime(out, time.hour, time.minute, time.second, time.nanosecond, options);
    }

    let appendTime(out: StringBuilder, hour: Int, minute: Int, second: Int, nanos: Int, options: TextOptions): Void {
      pad(out, hour, 2);
      if (!options.basic) { out.append(":"); }
      pad(out, minute, 2);
      if (!options.basic) { out.append(":"); }
      pad(out, second, 2);
      appendFraction(out, nanos, options.digits);
    }

Nanoseconds as a fraction: as many digits as needed (`digits` below
0), none for 0, or exactly `digits`, cut toward zero.

    let appendFraction(out: StringBuilder, nanos: Int, digits: Int): Void {
      if (digits < 0) {
        if (nanos == 0) { return; }
        var n = nanos;
        var width = 9;
        while (n % 10 == 0) {
          n = n / 10;
          width -= 1;
        }
        out.append(".");
        pad(out, n, width);
      } else if (digits > 0) {
        let width = if (digits > 9) { 9 } else { digits };
        var n = nanos;
        for (var k = width; k < 9; k += 1) { n = n / 10; }
        out.append(".");
        pad(out, n, width);
      }
    }

    let appendOffset(out: StringBuilder, seconds: Int, basic: Boolean): Void {
      out.append(if (seconds < 0) { "-" } else { "+" });
      let s = if (seconds < 0) { -seconds } else { seconds };
      pad(out, s / 3600, 2);
      if (!basic) { out.append(":"); }
      pad(out, s / 60 % 60, 2);
      if (s % 60 != 0) {
        if (!basic) { out.append(":"); }
        pad(out, s % 60, 2);
      }
    }

## Tests

Expected seconds since the epoch are Python's `datetime.timestamp()`
for the same date, time, and offset.

    let instantParts(text: String): String {
      let i = parseInstant(text) orelse panic();
      "${i.seconds.toString()} ${i.nanos.toString()}"
    }

    let errorOf(f: Attempt): String {
      do { f(); "ok" } catch (e) { e.message }
    }

The examples of RFC 3339, section 5.8, read as the RFC explains them,
with the leap seconds as second 59.

    test("RFC 3339's examples") {
      assert(instantParts("1985-04-12T23:20:50.52Z") == "482196050 520000000");
      assert((parseInstant("1985-04-12T23:20:50.52Z") orelse panic()).toString() == "1985-04-12T23:20:50.52Z");
      assert(instantParts("1996-12-19T16:39:57-08:00") == "851042397 0");
      assert((parseOffsetDateTime("1996-12-19T16:39:57-08:00") orelse panic()).toString() == "1996-12-19T16:39:57-08:00");
      assert(instantParts("1990-12-31T23:59:60Z") == "662687999 0");
      assert(instantParts("1990-12-31T15:59:60-08:00") == "662687999 0");
      assert((parseInstant("1990-12-31T23:59:60Z") orelse panic()).toString() == "1990-12-31T23:59:59Z");
      assert(instantParts("1937-01-01T12:00:27.87+00:20") == "-1041337173 870000000");
      assert((parseOffsetDateTime("1937-01-01T12:00:27.87+00:20") orelse panic()).toString() == "1937-01-01T12:00:27.87+00:20");
    }

RFC 3339 also allows `t` and `z` in lower case, a space for `T`, and
`-00:00`.

    test("RFC 3339's allowances") {
      assert(instantParts("1985-04-12t23:20:50.52z") == "482196050 520000000");
      assert(instantParts("1985-04-12 23:20:50.52Z") == "482196050 520000000");
      assert(instantParts("1985-04-12T23:20:50.52-00:00") == "482196050 520000000");
      assert((parseOffsetDateTime("1985-04-12T23:20:50-00:00") orelse panic()).toString() == "1985-04-12T23:20:50Z");
      assert(instantParts("2009-02-13T23:31:30.000000001Z") == "1234567890 1");
      assert(instantParts("1969-12-31T23:59:59.999999999Z") == "-1 999999999");
      assert(instantParts("0001-01-01T00:00:00Z") == "-62135596800 0");
      assert(instantParts("2000-02-29T12:00:00Z") == "951825600 0");
      assert(instantParts("2100-03-01T00:00:00Z") == "4107542400 0");
    }

ISO 8601's forms of the same values: basic, an offset in hours, a
comma before the fraction, minutes without seconds, and expanded
years. The examples are those ISO 8601:2004 uses throughout (April 12,
1985, 10:15:30, +04:00), whose text isn't free to quote.

    test("ISO 8601's forms") {
      assert(instantParts("19850412T232050Z") == "482196050 0");
      assert(instantParts("19850412T232050.52Z") == "482196050 520000000");
      assert(instantParts("19850412T101530+0400") == "482134530 0");
      assert(instantParts("19850412T101530+04") == "482134530 0");
      assert(instantParts("1985-04-12T10:15:30+04:00") == "482134530 0");
      assert(instantParts("1985-04-12T10:15:30+04") == "482134530 0");
      assert(instantParts("1985-04-12T23:20:50,52Z") == "482196050 520000000");
      assert(instantParts("1985-04-12T23:20Z") == "482196000 0");
      assert(instantParts("19850412T2320Z") == "482196000 0");
      assert(instantParts("0001-01-01T00:00:00Z") == "-62135596800 0");
      assert(instantParts("9999-12-31T23:59:59.999999999Z") == "253402300799 999999999");
      assert(instantParts("2026-12-30T09:30:00+01:00") == "1798619400 0");
      let odt = parseOffsetDateTime("19961219T163957-0800") orelse panic();
      assert(odt.offset.seconds == -28800 && odt.dateTime.toString() == "1996-12-19T16:39:57");
    }

    test("plain values from text") {
      assert((parsePlainDate("1985-04-12") orelse panic()).toString() == "1985-04-12");
      assert((parsePlainDate("19850412") orelse panic()).toString() == "1985-04-12");
      let first = parsePlainDate("0001-01-01") orelse panic();
      assert(first.year == 1i64 && first.month == 1 && first.day == 1);
      assert((parsePlainDate("0004-02-29") orelse panic()).day == 29);
      assert((parsePlainTime("23:20:50.52") orelse panic()).toString() == "23:20:50.52");
      assert((parsePlainTime("232050,52") orelse panic()).toString() == "23:20:50.52");
      assert((parsePlainTime("T23:20") orelse panic()).toString() == "23:20:00");
      assert((parsePlainTime("t2320") orelse panic()).toString() == "23:20:00");
      assert((parsePlainTime("23:59:60.5") orelse panic()).toString() == "23:59:59.5");
      assert((parsePlainTime("00:00:00.000000001") orelse panic()).nanosecond == 1);
      assert((parsePlainDateTime("1985-04-12T10:15:30") orelse panic()).toString() == "1985-04-12T10:15:30");
      assert((parsePlainDateTime("19850412T101530") orelse panic()).toString() == "1985-04-12T10:15:30");
      assert((parsePlainDateTime("1985-04-12 10:15") orelse panic()).toString() == "1985-04-12T10:15:00");
      assert((parseUtcOffset("+05:30") orelse panic()).seconds == 19800);
      assert((parseUtcOffset("+0530") orelse panic()).seconds == 19800);
      assert((parseUtcOffset("-05") orelse panic()).seconds == -18000);
      assert((parseUtcOffset("+00:19:32") orelse panic()).seconds == 1172);
      assert((parseUtcOffset("-001932") orelse panic()).seconds == -1172);
      assert((parseUtcOffset("Z") orelse panic()).seconds == 0);
      assert((parseUtcOffset("-00:00") orelse panic()).seconds == 0);
      assert((parseUtcOffset("+23:59:59") orelse panic()).seconds == 86399);
    }

    let durationTextParts(text: String): String {
      let d = parseDuration(text) orelse panic();
      "${d.seconds.toString()} ${d.nanos.toString()}"
    }

    test("durations from text and back") {
      assert(durationTextParts("PT1H30M") == "5400 0");
      assert(durationTextParts("PT36H") == "129600 0");
      assert(durationTextParts("PT0.5S") == "0 500000000");
      assert(durationTextParts("PT1,5S") == "1 500000000");
      assert(durationTextParts("-PT1M30.25S") == "-90 -250000000");
      assert(durationTextParts("+PT1S") == "1 0");
      assert(durationTextParts("PT0S") == "0 0");
      assert(durationTextParts("-PT0S") == "0 0");
      assert(durationTextParts("PT1H1S") == "3601 0");
      assert(durationTextParts("PT0.000000001S") == "0 1");
      assert(durationTextParts("PT315537897599.999999999S") == "315537897599 999999999");
      assert(durationTextParts("-PT315537897599.999999999S") == "-315537897599 -999999999");
      assert(durationTextParts("PT87649415H59M59.999999999S") == "315537897599 999999999");
      assert(durationTextParts("PT6311390400031622399.999999999S") == "6311390400031622399 999999999");
      assert(durationTextParts("-PT6311390400031622399.999999999S") == "-6311390400031622399 -999999999");
      assert(durationTextParts("PT1753164000008783H") == "6311390400031618800 0");
      assert(durationTextParts("PT1753164000008783H59M59.999999999S") == "6311390400031622399 999999999");
      assert((parseDuration("PT6311390400031622399.999999999S") orelse panic()).toString() == "PT1753164000008783H59M59.999999999S");
      assert((Duration.ofMilliseconds(90_000i64) orelse panic()).toString() == "PT1M30S");
      assert((parseDuration("PT3723.5S") orelse panic()).toString() == "PT1H2M3.5S");
      assert((parseDuration("-PT0.5S") orelse panic()).toString() == "-PT0.5S");
      assert((parseDuration("PT86400S") orelse panic()).toString() == "PT24H");
      assert((parseDuration("PT60M") orelse panic()).toString() == "PT1H");
      assert((parseDuration("PT0.000000001S") orelse panic()).toString() == "PT0.000000001S");
      assert(Duration.ofNanoseconds(0i64).toString() == "PT0S");
      assert(Duration.ofNanoseconds(-61_000_000_001i64).toString() == "-PT1M1.000000001S");
    }

    test("bad durations") {
      assert(errorOf { try parseDuration("") } == "expected 'P' at 0");
      assert(errorOf { try parseDuration("1H") } == "expected 'P' at 0");
      assert(errorOf { try parseDuration("P") } == "expected 'T' at 1");
      assert(errorOf { try parseDuration("P1D") } == "durations have no years, months, weeks, or days at 1");
      assert(errorOf { try parseDuration("P1DT1H") } == "durations have no years, months, weeks, or days at 1");
      assert(errorOf { try parseDuration("PT") } == "expected digits at 2");
      assert(errorOf { try parseDuration("PT1") } == "expected 'H', 'M', or 'S' at 3");
      assert(errorOf { try parseDuration("PT1.5M") } == "only seconds take a fraction at 3");
      assert(errorOf { try parseDuration("PT1S1M") } == "expected hours, minutes, then seconds, each at most once at 4");
      assert(errorOf { try parseDuration("PT1M1M") } == "expected hours, minutes, then seconds, each at most once at 4");
      assert(errorOf { try parseDuration("PT1.S") } == "expected fraction digits at 4");
      assert(errorOf { try parseDuration("PT0.1234567891S") } == "at most 9 fraction digits at 13");
      assert(errorOf { try parseDuration("pt1s") } == "expected 'P' at 0");
      assert(errorOf { try parseDuration("PT1S ") } == "unexpected text at 4");
      assert(errorOf { try parseDuration("PT1753164000008784H") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT6311390400031622400S") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("-PT6311390400031622400S") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT1753164000008783H60M") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT9223372036854775807S") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT9223372036854775807H") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT2562047788015216H") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT99999999999999999999H") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseDuration("PT99999999999999999999S") } == "duration out of range: the span of years -100000000000 to 100000000000 at 0");
    }

ISO 8601's expanded years: years 0 to 9999 in four digits, and any
in a sign and 6 to 12, both forms, as JS Temporal reads and writes
them past 9999 and before 0. Expected seconds for years Python's
`datetime` can't hold are from the formula in
[the calendar's tests](calendar.temper.md#tests).

    test("expanded years") {
      assert(instantParts("0000-01-01T00:00:00Z") == "-62167219200 0");
      assert(instantParts("+000000-01-01T00:00:00Z") == "-62167219200 0");
      assert(instantParts("-000001-12-31T23:59:59Z") == "-62167219201 0");
      assert(instantParts("+010000-01-01T00:00:00Z") == "253402300800 0");
      assert(instantParts("+002026-12-31T00:00:00Z") == "1798675200 0");
      assert(instantParts("-13800000000-01-01T00:00:00Z") == "-435485999767219200 0");
      assert(instantParts("-013800000000-01-01T00:00:00Z") == "-435485999767219200 0");
      assert(instantParts("-100000000000-01-01T00:00:00Z") == "-3155695262167219200 0");
      assert(instantParts("+100000000000-12-31T23:59:59.999999999Z") == "3155695137864403199 999999999");
      assert(instantParts("+0100000101T000000Z") == "253402300800 0");
      assert(instantParts("-0000011231T235959Z") == "-62167219201 0");
      assert(instantParts("-1000000000000101T000000Z") == "-3155695262167219200 0");
      assert(instantParts("+1000000000001231T235959,999999999Z") == "3155695137864403199 999999999");
      assert((parseInstant("+002026-12-31T00:00:00Z") orelse panic()).toString() == "2026-12-31T00:00:00Z");
      assert((parseInstant("+0000000101T000000Z") orelse panic()).toString() == "0000-01-01T00:00:00Z");
      let caesar = parsePlainDate("-000044-03-15") orelse panic();
      assert(caesar.year == -44i64 && caesar.month == 3 && caesar.day == 15);
      assert(formatPlainDate(caesar, { basic: true }) == "-0000440315");
      assert((parsePlainDate("-0000440315") orelse panic()).equals(caesar));
      assert((parsePlainDate("0000-02-29") orelse panic()).toString() == "0000-02-29");
      assert((parsePlainDateTime("-000044-03-15T12:00") orelse panic()).toString() == "-000044-03-15T12:00:00");
      let first = parseInstant("-100000000000-01-01T00:00:00Z") orelse panic();
      assert(formatInstant(first, { basic: true }) == "-1000000000000101T000000Z");
      let last = parseOffsetDateTime("+100000000000-12-31T18:59:59.999999999-05:00") orelse panic();
      assert(formatOffsetDateTime(last, { basic: true, digits: 3 }) == "+1000000000001231T185959.999-0500");
      assert((last.toInstant() orelse panic()).toString() == "+100000000000-12-31T23:59:59.999999999Z");
    }

Formatting, with the options: the basic form, and fixed fraction
digits, cut toward zero.

    test("formatting") {
      let i = parseInstant("1985-04-12T23:20:50.52Z") orelse panic();
      assert(formatInstant(i) == "1985-04-12T23:20:50.52Z");
      assert(formatInstant(i, { basic: true }) == "19850412T232050.52Z");
      assert(formatInstant(i, { digits: 3 }) == "1985-04-12T23:20:50.520Z");
      assert(formatInstant(i, { digits: 1 }) == "1985-04-12T23:20:50.5Z");
      assert(formatInstant(i, { digits: 0 }) == "1985-04-12T23:20:50Z");
      assert(formatInstant(i, { digits: 9, basic: true }) == "19850412T232050.520000000Z");
      assert(formatInstant(i, { digits: 12 }) == "1985-04-12T23:20:50.520000000Z");
      let early = parseInstant("0001-01-01T00:00:00.999Z") orelse panic();
      assert(formatInstant(early) == "0001-01-01T00:00:00.999Z");
      assert(formatInstant(early, { basic: true, digits: 2 }) == "00010101T000000.99Z");
      let odt = parseOffsetDateTime("1996-12-19T16:39:57-08:00") orelse panic();
      assert(formatOffsetDateTime(odt, { basic: true }) == "19961219T163957-0800");
      let amsterdam = parseOffsetDateTime("1937-01-01T12:00:27+00:19:32") orelse panic();
      assert(amsterdam.toString() == "1937-01-01T12:00:27+00:19:32");
      assert(formatOffsetDateTime(amsterdam, { basic: true }) == "19370101T120027+001932");
      let d = new PlainDate(1985i64, 4, 12) orelse panic();
      assert(formatPlainDate(d) == "1985-04-12");
      assert(formatPlainDate(d, { basic: true }) == "19850412");
      assert(formatPlainDate(new PlainDate(1i64, 1, 1) orelse panic()) == "0001-01-01");
      let t = parsePlainTime("23:20:50.52") orelse panic();
      assert(formatPlainTime(t, { basic: true }) == "232050.52");
      assert(formatPlainTime(t, { digits: 0 }) == "23:20:50");
      assert(formatPlainTime(PlainTime.midnight, { digits: 3 }) == "00:00:00.000");
      assert(formatPlainDateTime(parsePlainDateTime("1985-04-12T10:15:30.5") orelse panic(), { basic: true }) == "19850412T101530.5");
      assert(formatUtcOffset(UtcOffset.utc) == "+00:00");
      assert(formatUtcOffset(new UtcOffset(-12600) orelse panic()) == "-03:30");
      assert(formatUtcOffset(new UtcOffset(19800) orelse panic(), { basic: true }) == "+0530");
      assert(formatUtcOffset(new UtcOffset(-1) orelse panic()) == "-00:00:01");
    }

Text round trips, through every form, for instants across the range
and every offset form.

    test("round trips") {
      let texts = [
        "0001-01-01T00:00:00Z", "0001-12-31T23:59:59.999999999Z", "0004-02-29T12:00:00.5Z",
        "1582-10-15T00:00:00Z", "1969-12-31T23:59:59.000000001Z",
        "1970-01-01T00:00:00Z", "2000-02-29T23:59:59.1Z", "2026-12-30T09:30:00.123456Z",
        "9999-12-31T23:59:59.999999999Z", "0000-01-01T00:00:00Z", "-000001-12-31T23:59:59.999999999Z",
        "+010000-01-01T00:00:00Z", "-13800000000-06-30T12:00:00.000000001Z",
        "-100000000000-01-01T00:00:00Z", "+100000000000-12-31T23:59:59.999999999Z",
      ];
      for (let text of texts) {
        let i = parseInstant(text) orelse panic();
        assert(i.toString() == text) { i.toString() };
        let basic = formatInstant(i, { basic: true });
        assert(formatInstant(parseInstant(basic) orelse panic()) == text) { basic };
        let full = formatInstant(i, { digits: 9 });
        assert(Instant.compare(parseInstant(full) orelse panic(), i) == 0) { full };
      }
      let offsetTexts = [
        "2026-12-30T09:30:00+01:00", "2026-12-30T09:30:00-23:59:59", "2026-12-30T09:30:00+23:59", "2026-12-30T09:30:00Z",
        "-000044-03-15T12:00:00+01:00", "+100000000000-12-31T18:59:59-05:00",
      ];
      for (let text of offsetTexts) {
        let odt = parseOffsetDateTime(text) orelse panic();
        assert(odt.toString() == text) { odt.toString() };
        let basic = formatOffsetDateTime(odt, { basic: true });
        assert((parseOffsetDateTime(basic) orelse panic()).toString() == text) { basic };
      }
    }

Errors say what was expected, and where.

    test("bad text") {
      assert(errorOf { try parseInstant("") } == "expected 4 digits at 0");
      assert(errorOf { try parseInstant("85-04-12T00:00:00Z") } == "expected 4 digits at 0");
      assert(errorOf { try parseInstant("1985-04-12") } == "expected 'T' at 10");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50") } == "expected an offset or 'Z' at 19");
      assert(errorOf { try parseInstant("1985-13-12T00:00:00Z") } == "month out of range: 01 to 12 at 5");
      assert(errorOf { try parseInstant("1985-00-12T00:00:00Z") } == "month out of range: 01 to 12 at 5");
      assert(errorOf { try parseInstant("1985-02-29T00:00:00Z") } == "day out of range for 1985-02: 01 to 28 at 8");
      assert(errorOf { try parseInstant("1985-04-31T00:00:00Z") } == "day out of range for 1985-04: 01 to 30 at 8");
      assert(errorOf { try parseInstant("1985-04-12T24:00:00Z") } == "hour out of range: 00 to 23 at 11");
      assert(errorOf { try parseInstant("1985-04-12T23:60:00Z") } == "minute out of range: 00 to 59 at 14");
      assert(errorOf { try parseInstant("1985-04-12T23:59:61Z") } == "second out of range: 00 to 60 at 17");
      assert(errorOf { try parseInstant("1985-04-12T23Z") } == "expected ':' at 13");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50.Z") } == "expected fraction digits at 20");
      assert(errorOf { try parseInstant("1985-04-12T23:20.5Z") } == "expected an offset or 'Z' at 16");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50.1234567890Z") } == "at most 9 fraction digits at 29");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50+24:00") } == "offset hours out of range: 00 to 23 at 20");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50+01:60") } == "offset minutes out of range: 00 to 59 at 23");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50+1:00") } == "expected 2 digits at 20");
      assert(errorOf { try parseInstant("1985-04-12T232050Z") } == "expected ':' at 13");
      assert(errorOf { try parseInstant("19850412T23:20:50Z") } == "expected 2 digits at 11");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50+0100") } == "expected ':' at 22");
      assert(errorOf { try parseInstant("19850412T232050+01:00") } == "expected 2 digits at 18");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50Z ") } == "unexpected text at 20");
      assert(errorOf { try parseInstant(" 1985-04-12T23:20:50Z") } == "expected 4 digits at 0");
      assert(errorOf { try parseInstant("1985-04-12X23:20:50Z") } == "expected 'T' at 10");
      assert(errorOf { try parseInstant("1985-04-1223:20:50Z") } == "expected 'T' at 10");
      assert(errorOf { try parseInstant("10000-01-01T00:00:00Z") } == "expected 2 digits at 4");
      assert(errorOf { try parseInstant("-0001-01-01T00:00:00Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+10000-01-01T00:00:00Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+1000000000000-01-01T00:00:00Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+-1985-04-12T00:00:00Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+00198504T00Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("+10000000000000101T000000Z") } == "expected 6 to 12 year digits at 1");
      assert(errorOf { try parseInstant("-000000-01-01T00:00:00Z") } == "year 0 is 0000 or +000000, not -000000 at 0");
      assert(errorOf { try parseInstant("+100000000001-01-01T00:00:00Z") } == "year out of range: -100000000000 to +100000000000 at 0");
      assert(errorOf { try parseInstant("-999999999999-01-01T00:00:00Z") } == "year out of range: -100000000000 to +100000000000 at 0");
      assert(errorOf { try parseInstant("-100000000000-01-01T00:00:00+00:01") } == "instant out of range: years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parseInstant("+100000000000-12-31T23:59:59-00:01") } == "instant out of range: years -100000000000 to 100000000000 at 0");
      assert(errorOf { try parsePlainDate("+100000000000-12-32") } == "day out of range for +100000000000-12: 01 to 31 at 17");
      assert(errorOf { try parsePlainDate("-0000010229") } == "day out of range for -000001-02: 01 to 28 at 9");
      assert(errorOf { try parsePlainDate("+002026-1231") } == "expected '-' at 10");
      assert(errorOf { try parseInstant("1985-04-12T23:20:50\u{2212}08:00") } == "expected an offset or 'Z' at 19");
      assert(errorOf { try parsePlainDateTime("1985-04-12T10:15:30Z") } == "a plain date-time has no offset at 19");
      assert(errorOf { try parsePlainDateTime("1985-04-12T10:15:30+01:00") } == "a plain date-time has no offset at 19");
      assert(errorOf { try parsePlainDateTime("1985-04-12") } == "expected 'T' at 10");
      assert(errorOf { try parseOffsetDateTime("1985-04-12T10:15:30") } == "expected an offset or 'Z' at 19");
      assert(errorOf { try parsePlainDate("1985-04-12T00:00") } == "unexpected text at 10");
      assert(errorOf { try parsePlainDate("1985-0412") } == "expected '-' at 7");
      assert(errorOf { try parsePlainDate("198504-12") } == "expected 2 digits at 6");
      assert(errorOf { try parsePlainTime("24:00") } == "hour out of range: 00 to 23 at 0");
      assert(errorOf { try parsePlainTime("09") } == "expected 2 digits at 2");
      assert(errorOf { try parsePlainTime("09:30Z") } == "a plain time has no offset at 5");
      assert(errorOf { try parseUtcOffset("05:30") } == "expected an offset or 'Z' at 0");
      assert(errorOf { try parseUtcOffset("+05:30:60") } == "offset seconds out of range: 00 to 59 at 7");
      assert(errorOf { try parseUtcOffset("+0530:00") } == "unexpected text at 5");
    }

JSON is each value's text.

    let {
      JsonAdapter,
      JsonShapeError,
      JsonTextProducer,
      NullInterchangeContext,
      parseJson,
    } = import("std/json");

    let jsonText<T>(adapter: JsonAdapter<T>, value: T): String {
      let p = new JsonTextProducer();
      adapter.encodeToJson(value, p);
      p.toJsonString() orelse panic()
    }

    let jsonBack<T>(adapter: JsonAdapter<T>, text: String): String {
      let value = adapter.decodeFromJson(parseJson(text) orelse panic(), NullInterchangeContext.instance) orelse panic();
      jsonText(adapter, value)
    }

    let jsonError<T>(adapter: JsonAdapter<T>, text: String): String {
      do {
        adapter.decodeFromJson(parseJson(text) orelse panic(), NullInterchangeContext.instance);
        "ok"
      } catch (e) {
        if (e is JsonShapeError) { e.problem } else { e.message }
      }
    }

    test("JSON") {
      assert(jsonBack(Instant.jsonAdapter(), "\"1985-04-12T23:20:50.52Z\"") == "\"1985-04-12T23:20:50.52Z\"");
      assert(jsonBack(Instant.jsonAdapter(), "\"1996-12-19T16:39:57-08:00\"") == "\"1996-12-20T00:39:57Z\"");
      assert(jsonBack(Duration.jsonAdapter(), "\"PT90M\"") == "\"PT1H30M\"");
      assert(jsonBack(UtcOffset.jsonAdapter(), "\"+0530\"") == "\"+05:30\"");
      assert(jsonBack(PlainTime.jsonAdapter(), "\"09:30\"") == "\"09:30:00\"");
      assert(jsonBack(PlainDateTime.jsonAdapter(), "\"2026-12-30T09:30\"") == "\"2026-12-30T09:30:00\"");
      assert(jsonBack(OffsetDateTime.jsonAdapter(), "\"2026-12-30T09:30:00+01:00\"") == "\"2026-12-30T09:30:00+01:00\"");
      assert(jsonError(Instant.jsonAdapter(), "\"1985-04-12\"") == "expected Instant");
      assert(jsonError(Instant.jsonAdapter(), "0") == "expected Instant");
      assert(jsonError(Duration.jsonAdapter(), "\"P1D\"") == "expected Duration");
      assert(jsonBack(PlainDate.jsonAdapter(), "\"+002026-12-31\"") == "\"2026-12-31\"");
      assert(jsonBack(PlainDate.jsonAdapter(), "\"-0000440315\"") == "\"-000044-03-15\"");
      assert(jsonError(PlainDate.jsonAdapter(), "\"2026-12-31T00:00\"") == "expected PlainDate");
      assert(jsonBack(Instant.jsonAdapter(), "\"-013800000000-01-01T00:00:00Z\"") == "\"-13800000000-01-01T00:00:00Z\"");
    }
