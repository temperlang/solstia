# Calendar

The proleptic Gregorian calendar, as RFC 3339 and ISO 8601 use it:
today's leap-year rule extended to every year, before 1582 too, with
astronomical year numbering: year 0 is 1 BCE, and -1 is 2 BCE. Before
1582 a date is a count of days, not what people wrote then.

    let { Date } = import("std/temporal");
    let {
      InterchangeContext,
      JsonError,
      JsonProducer,
      JsonShapeError,
      JsonString,
      JsonSyntaxTree,
    } = import("std/json");

Years run from -100 billion to +100 billion: seven times the
universe's age (13.8 billion years) back, and as far ahead, with every
instant between exact to the nanosecond. Why this range is in
[vast time](../docs/time-range.md). Years are `Int64`s, since `Int`
stops at ±2.1 billion.

    export let minYear = -100_000_000_000i64;
    export let maxYear = 100_000_000_000i64;

    let dateRange(): InvalidTimeValue {
      new InvalidTimeValue("date out of range: years -100000000000 to 100000000000")
    }

    export let isLeapYear(year: Int64): Boolean {
      // Past `Int`, its remainder by 400 is divisible by 4, 100, and 400
      // just as it is.
      let y = if (year >= -smallYears && year <= smallYears) {
        year.toInt32() orelse panic()
      } else {
        (year % 400i64 orelse panic()).toInt32() orelse panic()
      };
      y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)
    }

    let monthDays = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

    /** The days in `month` (1 to 12) of `year`. */
    export let daysInMonth(year: Int64, month: Int): Int {
      if (month == 2 && isLeapYear(year)) { 29 } else { monthDays[month - 1] }
    }

## PlainDate

A date with no time or offset: `year`, `month` 1 to 12, and `day` 1
to the month's last, as JS Temporal's `PlainDate`. Text is ISO 8601's:
`2026-12-31`, and outside years 0 to 9999 the expanded form, a sign and
at least six digits: `+010000-01-01`, `-013800000000-01-01`.

std's `Date` holds years 1 to 9999 on every backend (Python's
`datetime.date` and C#'s `DateTime` have no more), so Solstia's dates
are its own, and convert to and from std's.

    @json
    export class PlainDate {
      public year: Int64;
      public month: Int;
      public day: Int;

      /** Throws an `InvalidTimeValue` for a field out of range. */
      public constructor(year: Int64, month: Int, day: Int): Void throws SolstiaError {
        if (year < minYear || year > maxYear) { throw dateRange(); }
        if (month < 1 || month > 12) { throw new InvalidTimeValue("month out of range: 1 to 12"); }
        let days = daysInMonth(year, month);
        if (day < 1 || day > days) {
          throw new InvalidTimeValue("day out of range for ${yearText(year)}-${twoDigits(month)}: 1 to ${days.toString()}");
        }
        this.year = year;
        this.month = month;
        this.day = day;
      }

      /** As the constructor, with an `Int` year (±2.1 billion), so `PlainDate.ymd(2026, 12, 31)` needs no `i64`. */
      public static ymd(year: Int, month: Int, day: Int): PlainDate throws SolstiaError {
        try new PlainDate(year.toInt64(), month, day)
      }

      /** std's date as Solstia's: every one is in range. */
      public static fromDate(date: Date): PlainDate {
        new PlainDate(date.year.toInt64(), date.month, date.day) orelse panic()
      }

      /** As std's `Date`: throws an `InvalidTimeValue` outside years 1 to 9999. */
      public toDate(): Date throws SolstiaError {
        if (year < 1i64 || year > 9999i64) {
          throw new InvalidTimeValue("date out of range for std's Date: years 1 to 9999");
        }
        new Date(year.toInt32() orelse panic(), month, day) orelse panic()
      }

      /** The date `days` later (earlier, if negative); throws an `InvalidTimeValue` past the years. */
      public plusDays(days: Int): PlainDate throws SolstiaError {
        try dateOfEpochDay(epochDay(this) + days.toInt64())
      }

      /** The date `months` later, the same day or the month's last; throws an `InvalidTimeValue` past the years. */
      public plusMonths(months: Int): PlainDate throws SolstiaError {
        let total = year * 12i64 + (month - 1).toInt64() + months.toInt64();
        let newYear = floorDivide64(total, 12i64);
        let newMonth = (total - newYear * 12i64).toInt32() orelse panic();
        try constrained(newYear, newMonth + 1, day)
      }

      /** The date `years` later, the same day or, from February 29th, the 28th; throws an `InvalidTimeValue` past the years. */
      public plusYears(years: Int): PlainDate throws SolstiaError {
        try constrained(year + years.toInt64(), month, day)
      }

      /** By year, month, then day. */
      public static compare(a: PlainDate, b: PlainDate): Int {
        if (a.year != b.year) {
          if (a.year < b.year) { -1 } else { 1 }
        } else if (a.month != b.month) {
          compareInts(a.month, b.month)
        } else {
          compareInts(a.day, b.day)
        }
      }

      /** The same date: `compare(this, other) == 0`. */
      public equals(other: PlainDate): Boolean { year == other.year && month == other.month && day == other.day }

      public toString(): String { plainDateText(year, month, day, false) }

      public encodeToJson(p: JsonProducer): Void { p.stringValue(toString()); }

      public static decodeFromJson(t: JsonSyntaxTree, ic: InterchangeContext): PlainDate throws JsonError {
        if (t is JsonString) {
          parsePlainDate(t.content) orelse throw new JsonShapeError("expected PlainDate")
        } else {
          throw new JsonShapeError("expected PlainDate")
        }
      }
    }

A date, or the month's last day if `day` is past it.

    let constrained(year: Int64, month: Int, day: Int): PlainDate throws SolstiaError {
      if (year < minYear || year > maxYear) { throw dateRange(); }
      let last = daysInMonth(year, month);
      try new PlainDate(year, month, if (day > last) { last } else { day })
    }

## Epoch days

A date as days since 1970-01-01 (negative before), and back: about
±36.5 trillion days over the range, so an `Int64`.

    export let epochDay(date: PlainDate): Int64 {
      daysFromCivil(date.year, date.month, date.day)
    }

    /** Throws an `InvalidTimeValue` outside the years. */
    export let dateOfEpochDay(day: Int64): PlainDate throws SolstiaError {
      if (day < minEpochDay || day > maxEpochDay) { throw dateRange(); }
      civilFromDays(day)
    }

    let minEpochDay = -36_524_250_719_528i64;
    let maxEpochDay = 36_524_249_280_837i64;

By Howard Hinnant's algorithms (`days_from_civil` and
`civil_from_days`, public domain), which count in 400-year eras from
March 1st, so that leap days come last. They run in `Int`s, for years
to about ±1 million; past those, whole eras come off first, since 400
years are always 146,097 days, and are added back in `Int64`s. `Int64`
division is slow where `Int64` isn't native (JavaScript, Lua 5.1, and
LuaJIT), so common dates skip it: two comparisons and two conversions
are all they pay for the range.

    let daysFromCivil(year: Int64, month: Int, day: Int): Int64 {
      if (year >= -smallYears && year <= smallYears) {
        return daysFromCivilInt(year.toInt32() orelse panic(), month, day).toInt64();
      }
      let eras = floorDivide64(year, 400i64);
      let yearOfEra = (year - eras * 400i64).toInt32() orelse panic();
      eras * 146097i64 + daysFromCivilInt(yearOfEra, month, day).toInt64()
    }

    let civilFromDays(days: Int64): PlainDate {
      if (days >= -smallDays && days <= smallDays) {
        return civilFromDaysInt(days.toInt32() orelse panic());
      }
      let eras = floorDivide64(days, 146097i64);
      let d = civilFromDaysInt((days - eras * 146097i64).toInt32() orelse panic());
      new PlainDate(eras * 400i64 + d.year, d.month, d.day) orelse panic()
    }

Where `Int`s suffice: the eras' days (2,500 eras by ±1 million years)
stay well inside `Int`.

    let smallYears = 1_000_000i64;
    let smallDays = 300_000_000i64;

    let daysFromCivilInt(year: Int, month: Int, day: Int): Int {
      let y = if (month <= 2) { year - 1 } else { year };
      let era = floorDivide(y, 400);
      let yearOfEra = y - era * 400;
      let shiftedMonth = if (month > 2) { month - 3 } else { month + 9 };
      let dayOfYear = (153 * shiftedMonth + 2) / 5 + day - 1;
      let dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear;
      era * 146097 + dayOfEra - 719468
    }

    let civilFromDaysInt(days: Int): PlainDate {
      let z = days + 719468;
      let era = floorDivide(z, 146097);
      let dayOfEra = z - era * 146097;
      let yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365;
      let dayOfShiftedYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100);
      let shiftedMonth = (5 * dayOfShiftedYear + 2) / 153;
      let day = dayOfShiftedYear - (153 * shiftedMonth + 2) / 5 + 1;
      let month = if (shiftedMonth < 10) { shiftedMonth + 3 } else { shiftedMonth - 9 };
      let year = yearOfEra + era * 400 + (if (month <= 2) { 1 } else { 0 });
      new PlainDate(year.toInt64(), month, day) orelse panic()
    }

Division toward minus infinity, for a positive divisor.

    let floorDivide(a: Int, b: Int): Int {
      let q = a / b orelse panic();
      if (q * b > a) { q - 1 } else { q }
    }

    let floorDivide64(a: Int64, b: Int64): Int64 {
      let q = a / b orelse panic();
      if (q * b > a) { q - 1i64 } else { q }
    }

## Tests

Expected epoch days are from Python's `date.toordinal()`, less
719,163, its count for 1970-01-01, and outside its years 1 to 9999
from the same formula Python's `toordinal` uses (days before the year
are 365 a year plus its leap days, by floor division), which agrees
with Hinnant's on 200,000 random dates across the range.

    let date(year: Int64, month: Int, day: Int): PlainDate { new PlainDate(year, month, day) orelse panic() }

    test("leap years") {
      for (let y of [2024i64, 2000i64, 1600i64, 400i64, 0i64, -4i64, -400i64, -9996i64, -13_800_000_000i64, 100_000_000_000i64]) {
        assert(isLeapYear(y)) { y.toString() };
      }
      for (let y of [2023i64, 2100i64, 1900i64, 1i64, -1i64, -100i64, -9999i64, 99_999_999_900i64, -100_000_000_100i64]) {
        assert(!isLeapYear(y)) { y.toString() };
      }
      assert(daysInMonth(2024i64, 2) == 29);
      assert(daysInMonth(2023i64, 2) == 28);
      assert(daysInMonth(2100i64, 2) == 28);
      assert(daysInMonth(0i64, 2) == 29);
      assert(daysInMonth(-1i64, 2) == 28);
      assert(daysInMonth(2026i64, 4) == 30);
      assert(daysInMonth(2026i64, 12) == 31);
    }

    test("epoch days") {
      let cases: List<List<Int64>> = [
        [1970i64, 1i64, 1i64, 0i64], [1969i64, 12i64, 31i64, -1i64], [2000i64, 2i64, 29i64, 11016i64],
        [2000i64, 3i64, 1i64, 11017i64], [2026i64, 12i64, 30i64, 20817i64], [1900i64, 3i64, 1i64, -25508i64],
        [1600i64, 2i64, 29i64, -135081i64], [1i64, 1i64, 1i64, -719162i64], [1i64, 12i64, 31i64, -718798i64],
        [4i64, 2i64, 29i64, -718008i64], [401i64, 3i64, 1i64, -573006i64], [9999i64, 12i64, 31i64, 2932896i64],
        [10000i64, 1i64, 1i64, 2932897i64], [0i64, 1i64, 1i64, -719528i64], [0i64, 2i64, 29i64, -719469i64],
        [-1i64, 12i64, 31i64, -719529i64], [-4712i64, 1i64, 1i64, -2440550i64],
        [-999_999_999i64, 1i64, 1i64, -365_243_219_162i64],
        [4_500_000_000i64, 6i64, 15i64, 1_643_590_530_638i64],
        [-13_800_000_000i64, 1i64, 1i64, -5_040_347_219_528i64],
        [-100_000_000_000i64, 1i64, 1i64, -36_524_250_719_528i64],
        [100_000_000_000i64, 12i64, 31i64, 36_524_249_280_837i64],
      ];
      for (let c of cases) {
        let d = date(c[0], c[1].toInt32() orelse panic(), c[2].toInt32() orelse panic());
        assert(epochDay(d) == c[3]) { "${d.toString()}: ${epochDay(d).toString()}" };
        let back = dateOfEpochDay(c[3]) orelse panic();
        assert(back.equals(d)) { back.toString() };
      }
    }

Every day of a 400-year cycle, of the years at both ends, and around
year 0, the universe's start, and where the arithmetic widens comes back from its epoch day, one day
after the day before.

    test("epoch days round trip") {
      let starts = [
        -719161i64, 2932896i64 - 366i64, -1000i64, -719528i64 - 400i64,
        -36_524_250_719_528i64 + 1i64, 36_524_249_280_837i64 - 400i64, -5_040_347_219_528i64 - 200i64,
        // Around years ±1,000,000 and days ±300,000,000, where Int64 division starts.
        364_522_972i64 - 400i64, -365_962_028i64 - 400i64, 300_000_000i64 - 400i64, -300_000_000i64 - 400i64,
      ];
      for (let start of starts) {
        var previous = dateOfEpochDay(start - 1i64) orelse panic();
        let end = if (start == -719161i64) { start + 146097i64 } else { start + 800i64 };
        for (var day = start; day < end && day <= 36_524_249_280_837i64; day += 1i64) {
          let d = dateOfEpochDay(day) orelse panic();
          assert(epochDay(d) == day) { day.toString() };
          let next = previous.day == daysInMonth(previous.year, previous.month);
          let ok = if (next) {
            d.day == 1 && (d.month == previous.month + 1 || d.month == 1 && previous.month == 12 && d.year == previous.year + 1i64)
          } else {
            d.day == previous.day + 1 && d.month == previous.month && d.year == previous.year
          };
          assert(ok) { d.toString() };
          previous = d;
        }
      }
    }

    test("epoch days out of range") {
      let range = "date out of range: years -100000000000 to 100000000000";
      assert(message { try dateOfEpochDay(-36_524_250_719_529i64) } == range);
      assert(message { try dateOfEpochDay(36_524_249_280_838i64) } == range);
      assert(message { try dateOfEpochDay(-9_223_372_036_854_775_807i64 - 1i64) } == range);
      assert(message { try dateOfEpochDay(9_223_372_036_854_775_807i64) } == range);
    }

Dates check their fields, at the ends of the range and around year 0
too, and order by year, month, and day.

    test("plain dates") {
      let d = date(2026i64, 12, 31);
      assert(d.year == 2026i64 && d.month == 12 && d.day == 31);
      assert(d.toString() == "2026-12-31");
      assert(date(0i64, 1, 1).toString() == "0000-01-01");
      assert(date(-1i64, 12, 31).toString() == "-000001-12-31");
      assert(date(10000i64, 1, 1).toString() == "+010000-01-01");
      assert(date(-13_800_000_000i64, 1, 1).toString() == "-13800000000-01-01");
      assert(date(-100_000_000_000i64, 1, 1).toString() == "-100000000000-01-01");
      assert(date(100_000_000_000i64, 12, 31).toString() == "+100000000000-12-31");
      assert(date(0i64, 2, 29).day == 29);
      let range = "date out of range: years -100000000000 to 100000000000";
      assert(message { try new PlainDate(100_000_000_001i64, 1, 1) } == range);
      assert(message { try new PlainDate(-100_000_000_001i64, 12, 31) } == range);
      assert(message { try new PlainDate(2023i64, 2, 29) } == "day out of range for 2023-02: 1 to 28");
      assert(message { try new PlainDate(-1i64, 2, 29) } == "day out of range for -000001-02: 1 to 28");
      assert(message { try new PlainDate(2023i64, 13, 1) } == "month out of range: 1 to 12");
      assert(message { try new PlainDate(2023i64, 0, 1) } == "month out of range: 1 to 12");
      assert(message { try new PlainDate(2023i64, 1, 0) } == "day out of range for 2023-01: 1 to 31");
      assert(PlainDate.compare(date(2026i64, 12, 30), date(2026i64, 12, 31)) == -1);
      assert(PlainDate.compare(date(2027i64, 1, 1), date(2026i64, 12, 31)) == 1);
      assert(PlainDate.compare(date(-1i64, 12, 31), date(0i64, 1, 1)) == -1);
      assert(PlainDate.compare(date(1i64, 1, 1), date(1i64, 1, 1)) == 0);
      assert(date(-5i64, 3, 1).equals(date(-5i64, 3, 1)));
      assert((PlainDate.ymd(2026, 12, 31) orelse panic()).equals(d));
      assert((PlainDate.ymd(-44, 3, 15) orelse panic()).toString() == "-000044-03-15");
      assert((PlainDate.ymd(-2_147_483_647 - 1, 1, 1) orelse panic()).year == -2_147_483_648i64);
      assert((PlainDate.ymd(2_147_483_647, 12, 31) orelse panic()).toString() == "+2147483647-12-31");
      assert(message { try PlainDate.ymd(2023, 2, 29) } == "day out of range for 2023-02: 1 to 28");
      assert(message { try PlainDate.ymd(2023, 13, 1) } == "month out of range: 1 to 12");
      assert(!date(-5i64, 3, 1).equals(date(5i64, 3, 1)));
      assert(!date(5i64, 3, 1).equals(date(5i64, 3, 2)));
    }

Days, months, and years add on the calendar. A month or a year later
keeps the day, or, past the month's end, takes its last day, as JS
Temporal's `constrain` and java.time do: a month after January 31st is
February 28th or 29th.

    test("date arithmetic") {
      let d = date(2026i64, 12, 31);
      let text(p: PlainDate): String { p.toString() }
      assert(text(d.plusDays(1) orelse panic()) == "2027-01-01");
      assert(text(d.plusDays(-1) orelse panic()) == "2026-12-30");
      assert(text(d.plusDays(0) orelse panic()) == "2026-12-31");
      assert(text(date(2024i64, 1, 1).plusDays(60) orelse panic()) == "2024-03-01");
      assert(text(d.plusDays(2_147_483_647) orelse panic()) == "+5881637-07-10");
      assert(text(d.plusDays(-2_147_483_647 - 1) orelse panic()) == "-5877584-06-21");
      assert(text(date(2026i64, 1, 31).plusMonths(1) orelse panic()) == "2026-02-28");
      assert(text(date(2024i64, 1, 31).plusMonths(1) orelse panic()) == "2024-02-29");
      assert(text(date(2026i64, 3, 31).plusMonths(-1) orelse panic()) == "2026-02-28");
      assert(text(date(2026i64, 12, 15).plusMonths(1) orelse panic()) == "2027-01-15");
      assert(text(date(2026i64, 1, 15).plusMonths(-1) orelse panic()) == "2025-12-15");
      assert(text(date(2026i64, 5, 31).plusMonths(13) orelse panic()) == "2027-06-30");
      assert(text(date(0i64, 1, 1).plusMonths(-1) orelse panic()) == "-000001-12-01");
      assert(text(d.plusMonths(2_147_483_647) orelse panic()) == "+178958997-07-31");
      assert(text(date(2026i64, 1, 31).plusMonths(-2_147_483_647 - 1) orelse panic()) == "-178954945-05-31");
      assert(text(date(2024i64, 2, 29).plusYears(1) orelse panic()) == "2025-02-28");
      assert(text(date(2024i64, 2, 29).plusYears(4) orelse panic()) == "2028-02-29");
      assert(text(date(2024i64, 2, 29).plusYears(-2024) orelse panic()) == "0000-02-29");
      assert(text(date(2026i64, 7, 4).plusYears(2_147_483_647) orelse panic()) == "+2147485673-07-04");
      let range = "date out of range: years -100000000000 to 100000000000";
      let last = date(100_000_000_000i64, 12, 31);
      let first = date(-100_000_000_000i64, 1, 1);
      assert(message { try last.plusDays(1) } == range);
      assert(message { try first.plusDays(-1) } == range);
      assert(message { try last.plusMonths(1) } == range);
      assert(message { try first.plusMonths(-1) } == range);
      assert(message { try last.plusYears(1) } == range);
      assert(message { try first.plusYears(-1) } == range);
      assert(text(last.plusDays(-1) orelse panic()) == "+100000000000-12-30");
    }

std's dates convert both ways, and only years 1 to 9999 go back.

    test("std's dates") {
      let d = PlainDate.fromDate(new Date(2026, 12, 31) orelse panic());
      assert(d.equals(date(2026i64, 12, 31)));
      let back = date(2026i64, 12, 31).toDate() orelse panic();
      assert(back.year == 2026 && back.month == 12 && back.day == 31);
      let first = date(1i64, 1, 1).toDate() orelse panic();
      assert(first.year == 1 && first.month == 1 && first.day == 1);
      let last = date(9999i64, 12, 31).toDate() orelse panic();
      assert(PlainDate.fromDate(last).equals(date(9999i64, 12, 31)));
      let range = "date out of range for std's Date: years 1 to 9999";
      assert(message { try date(0i64, 12, 31).toDate() } == range);
      assert(message { try date(10000i64, 1, 1).toDate() } == range);
      assert(message { try date(-13_800_000_000i64, 1, 1).toDate() } == range);
    }
