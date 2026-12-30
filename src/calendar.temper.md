# Calendar

The proleptic Gregorian calendar, as RFC 3339 and ISO 8601 use it:
today's leap-year rule extended to every year, before 1582 too, with a
year 0 (1 BCE) and negative years before it. Dates are std's `Date`,
not a class of Solstia's own, so they're the same values std and its
backends' native dates are.

    let { Date } = import("std/temporal");

Solstia's years run from 1 to 9999, as RFC 3339's four digits write
them but for year 0, and as protobuf's `Timestamp` and CEL do. Instants
cover the same years, in UTC. That's also the range std's `Date` has
on every backend: Python's `datetime.date` and C#'s `DateTime` have no
year 0 or before, so a range reaching back past year 1 would give
different answers by language.

    export let minYear = 1;
    export let maxYear = 9999;

    export let isLeapYear(year: Int): Boolean {
      year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
    }

    let monthDays = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

    /** The days in `month` (1 to 12) of `year`. */
    export let daysInMonth(year: Int, month: Int): Int {
      if (month == 2 && isLeapYear(year)) { 29 } else { monthDays[month - 1] }
    }

## Epoch days

A date as days since 1970-01-01 (negative before), and back. Exact for
Solstia's years and far beyond.

    export let epochDay(date: Date): Int {
      daysFromCivil(date.year, date.month, date.day)
    }

    /** Throws an `InvalidTimeValue` outside years 1 to 9999. */
    export let dateOfEpochDay(day: Int): Date throws SolstiaError {
      if (day < minEpochDay || day > maxEpochDay) { throw dateRange(); }
      civilFromDays(day)
    }

    let minEpochDay = -719162;
    let maxEpochDay = 2932896;

    let dateRange(): InvalidTimeValue { new InvalidTimeValue("date out of range: years 1 to 9999") }

By Howard Hinnant's algorithms (`days_from_civil` and
`civil_from_days`, public domain), which count in 400-year eras from
March 1st, so that leap days come last.

    let daysFromCivil(year: Int, month: Int, day: Int): Int {
      let y = if (month <= 2) { year - 1 } else { year };
      let era = floorDivide(y, 400);
      let yearOfEra = y - era * 400;
      let shiftedMonth = if (month > 2) { month - 3 } else { month + 9 };
      let dayOfYear = (153 * shiftedMonth + 2) / 5 + day - 1;
      let dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear;
      era * 146097 + dayOfEra - 719468
    }

    let civilFromDays(days: Int): Date {
      let z = days + 719468;
      let era = floorDivide(z, 146097);
      let dayOfEra = z - era * 146097;
      let yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365;
      let dayOfShiftedYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100);
      let shiftedMonth = (5 * dayOfShiftedYear + 2) / 153;
      let day = dayOfShiftedYear - (153 * shiftedMonth + 2) / 5 + 1;
      let month = if (shiftedMonth < 10) { shiftedMonth + 3 } else { shiftedMonth - 9 };
      let year = yearOfEra + era * 400 + (if (month <= 2) { 1 } else { 0 });
      new Date(year, month, day) orelse panic()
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
719,163, its count for 1970-01-01. The leap-year rule holds for years
before 1 too, for other code's sake, though Solstia's dates start
there.

    let date(year: Int, month: Int, day: Int): Date { new Date(year, month, day) orelse panic() }

    test("leap years") {
      for (let y of [2024, 2000, 1600, 400, 0, -4, -400, -9996]) {
        assert(isLeapYear(y)) { y.toString() };
      }
      for (let y of [2023, 2100, 1900, 1, -1, -100, -9999]) {
        assert(!isLeapYear(y)) { y.toString() };
      }
      assert(daysInMonth(2024, 2) == 29);
      assert(daysInMonth(2023, 2) == 28);
      assert(daysInMonth(2100, 2) == 28);
      assert(daysInMonth(0, 2) == 29);
      assert(daysInMonth(2026, 4) == 30);
      assert(daysInMonth(2026, 12) == 31);
    }

    test("epoch days") {
      let cases: List<List<Int>> = [
        [1970, 1, 1, 0], [1969, 12, 31, -1], [2000, 2, 29, 11016],
        [2000, 3, 1, 11017], [2026, 12, 30, 20817], [1900, 3, 1, -25508],
        [1600, 2, 29, -135081], [1, 1, 1, -719162], [1, 12, 31, -718798],
        [4, 2, 29, -718008], [401, 3, 1, -573006], [9999, 12, 31, 2932896],
      ];
      for (let c of cases) {
        let d = date(c[0], c[1], c[2]);
        assert(epochDay(d) == c[3]) { "${d.toString()}: ${epochDay(d).toString()}" };
        let back = dateOfEpochDay(c[3]) orelse panic();
        assert(back.year == c[0] && back.month == c[1] && back.day == c[2]) { back.toString() };
      }
    }

Every day of a 400-year cycle and of the years at both ends comes back
from its epoch day, one day after the day before.

    test("epoch days round trip") {
      for (let start of [-719161, 2932896 - 366, -1000]) {
        var previous = dateOfEpochDay(start - 1) orelse panic();
        let end = if (start == -719161) { start + 146097 } else { start + 367 };
        for (var day = start; day < end && day <= 2932896; day += 1) {
          let d = dateOfEpochDay(day) orelse panic();
          assert(epochDay(d) == day) { day.toString() };
          let next = previous.day == daysInMonth(previous.year, previous.month);
          let ok = if (next) {
            d.day == 1 && (d.month == previous.month + 1 || d.month == 1 && previous.month == 12 && d.year == previous.year + 1)
          } else {
            d.day == previous.day + 1 && d.month == previous.month && d.year == previous.year
          };
          assert(ok) { d.toString() };
          previous = d;
        }
      }
    }

    test("epoch days out of range") {
      assert(rangeMessage(-719163) == "date out of range: years 1 to 9999");
      assert(rangeMessage(2932897) == "date out of range: years 1 to 9999");
    }

    let rangeMessage(day: Int): String {
      do { dateOfEpochDay(day); "ok" } catch (e) { e.message }
    }
