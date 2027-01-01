// A tour of Solstia, from C++: `sol`, a small command about time.
//
// Given an instant or a zoned date-time and some tz ids, `sol at` prints
// the instant in each zone. `sol transitions` prints a zone's changes of
// offset in a year, `sol month` a month's calendar there, with the days
// that aren't 24 hours long, `sol read` what some text is, and `sol
// between` the exact duration between two times.
//
// The same program exists for each language Solstia supports, and they all
// print the same text for the same arguments. See demos/README.md for how
// to run them.

#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

#include "solstia/init.hpp"

using solstia::Duration;
using solstia::Instant;
using solstia::InvalidTimeText;
using solstia::PlainDate;
using solstia::PlainDateTime;
using solstia::SolstiaError;
using solstia::TimeZone;

static char const usage[] = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
static char const * const months[] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
static char const * const weekdays[] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};

// A Solstia error, and the text it was reading, if any, thrown by `must`.
struct Mistake {
  std::shared_ptr<SolstiaError> error;
  std::string text;
};

// Temper's errors come back in an Expected, the error or the value: the
// value, or the error thrown as a mistake in `text`.
template <typename T>
static T must(temper::core::Expected<T, std::shared_ptr<SolstiaError>> result, std::string const & text = "") {
  if (!result.has_value()) throw Mistake{result.error(), text};
  return result.value();
}

// 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
static int weekdayNumber(std::shared_ptr<PlainDate> const & date) {
  return static_cast<int>(((solstia::epochDay(date) + 3) % 7 + 7) % 7);
}

static std::shared_ptr<Duration> const oneNanosecond = Duration::ofNanoseconds(1);

// snippet: at
// An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
static std::shared_ptr<Instant> readTime(std::string const & text) {
  if (text.find('[') != std::string::npos) return must(solstia::parseZonedDateTime(text), text)->instant;
  return must(solstia::parseInstant(text), text);
}

static void at(std::string const & time, std::vector<std::string> const & ids) {
  auto instant = readTime(time);
  std::vector<std::shared_ptr<TimeZone>> zones;
  for (auto const & id : ids) zones.push_back(must(TimeZone::fromId(id)));
  std::cout << instant->toString().str() << "\n";
  for (auto const & zone : zones) {
    auto zoned = must(instant->toZonedDateTime(zone));
    std::cout << zoned->toString().str() << " " << zoned->abbreviation.str() << "\n";
  }
}
// end snippet

// snippet: transitions
// Each change of offset from `start` up to `end`, as the wall clock sees
// it: a gap when it jumps ahead, an overlap when it goes back.
static std::vector<std::string> transitions(
    std::shared_ptr<TimeZone> const & zone, std::shared_ptr<Instant> const & start, std::shared_ptr<Instant> const & end) {
  std::vector<std::string> lines;
  for (auto t = zone->nextTransition(must(start->minus(oneNanosecond))); t && Instant::compare(t, end) < 0;
       t = zone->nextTransition(t)) {
    auto justBefore = must(t->minus(oneNanosecond));
    auto before = zone->offsetAt(justBefore);
    auto after = zone->offsetAt(t);
    int change = after->seconds - before->seconds;
    lines.push_back(t->toString().str() + ": " + must(t->toOffsetDateTime(before))->toString().str() + " " +
                    zone->abbreviationAt(justBefore).str() + " becomes " + must(t->toOffsetDateTime(after))->toString().str() +
                    " " + zone->abbreviationAt(t).str() + ", a " + must(Duration::make(std::abs(change)))->toString().str() +
                    (change > 0 ? " gap" : " overlap"));
  }
  return lines;
}
// end snippet

static std::shared_ptr<Instant> startOfYear(std::shared_ptr<TimeZone> const & zone, int year) {
  return must(must(PlainDateTime::ymdHms(year, 1, 1, 0, 0))->atZone(zone))->instant;
}

static void yearTransitions(std::string const & id, int year) {
  auto zone = must(TimeZone::fromId(id));
  auto start = startOfYear(zone, year);
  std::cout << id << " in " << year << ", from " << zone->offsetAt(start)->toString().str() << " "
            << zone->abbreviationAt(start).str() << "\n";
  auto lines = transitions(zone, start, startOfYear(zone, year + 1));
  if (lines.empty()) std::cout << "no transitions\n";
  for (auto const & line : lines) std::cout << line << "\n";
}

// snippet: month
static void month(std::string const & id, int year, int month) {
  auto zone = must(TimeZone::fromId(id));
  auto first = must(PlainDate::ymd(year, month, 1));
  int days = solstia::daysInMonth(year, month);
  // Each day starts at its first instant there, midnight, or when a gap
  // at midnight ends; a skipped day starts when the next one does.
  std::vector<std::shared_ptr<Instant>> starts;
  for (int k = 0; k <= days; k++) starts.push_back(must(PlainDateTime::make(must(first->plusDays(k)))->atZone(zone))->instant);
  std::vector<std::shared_ptr<Duration>> lengths;
  for (int k = 0; k < days; k++) lengths.push_back(starts[k]->until(starts[k + 1]));
  std::cout << months[month - 1] << " " << year << " in " << id << "\n";
  std::cout << " Mo  Tu  We  Th  Fr  Sa  Su\n";
  std::vector<std::string> cells(weekdayNumber(first), "    ");
  for (int k = 0; k < days; k++) {
    char cell[16];
    if (lengths[k]->seconds == 0) std::snprintf(cell, sizeof cell, " -- ");
    else std::snprintf(cell, sizeof cell, " %2d%c", k + 1, lengths[k]->seconds == 86400 ? ' ' : '*');
    cells.push_back(cell);
  }
  for (std::size_t row = 0; row < cells.size(); row += 7) {
    std::string line;
    for (std::size_t k = row; k < row + 7 && k < cells.size(); k++) line += cells[k];
    std::cout << line.substr(0, line.find_last_not_of(' ') + 1) << "\n";
  }
  for (int k = 0; k < days; k++) {
    if (lengths[k]->seconds == 86400) continue;
    auto date = must(first->plusDays(k))->toString().str();
    if (lengths[k]->seconds == 0) std::cout << date << " is skipped\n";
    else std::cout << date << " lasts " << lengths[k]->toString().str() << "\n";
  }
  for (auto const & line : transitions(zone, starts[0], starts[days])) std::cout << line << "\n";
}
// end snippet

// snippet: read
// What the text is, tried as each kind it could be.
static void read(std::string const & text) {
  if (text.find('[') != std::string::npos) {
    auto zoned = must(solstia::parseZonedDateTime(text), text);
    std::cout << "zoned date-time: " << zoned->toString().str() << "\ninstant: " << zoned->instant->toString().str()
              << "\nabbreviation: " << zoned->abbreviation.str() << "\n";
    return;
  }
  std::size_t p = text.find_first_not_of("+-");
  if (p != std::string::npos && (text[p] == 'P' || text[p] == 'p')) {
    auto duration = must(solstia::parseDuration(text), text);
    std::cout << "duration: " << duration->toString().str() << "\nseconds: " << duration->seconds
              << ", nanoseconds: " << duration->nanos << "\n";
    return;
  }
  auto seen = solstia::parseOffsetDateTime(text);
  if (seen.has_value()) {
    auto instant = must(seen.value()->toInstant(), text);
    std::cout << "offset date-time: " << seen.value()->toString().str() << "\ninstant: " << instant->toString().str()
              << "\nepoch seconds: " << instant->seconds << "\n";
    return;
  }
  auto plain = solstia::parsePlainDateTime(text);
  if (plain.has_value()) {
    std::cout << "plain date-time: " << plain.value()->toString().str() << "\nweekday: "
              << weekdays[weekdayNumber(plain.value()->date)] << "\n";
    return;
  }
  auto date = solstia::parsePlainDate(text);
  // The mistake as a date-time with its offset, the fullest form.
  if (!date.has_value()) throw Mistake{seen.error(), text};
  auto d = date.value();
  std::cout << "plain date: " << d->toString().str() << "\nweekday: " << weekdays[weekdayNumber(d)]
            << "\nepoch day: " << solstia::epochDay(d) << "\nleap year: " << (solstia::isLeapYear(d->year) ? "yes" : "no")
            << "\n";
}
// end snippet

// snippet: between
static void between(std::string const & a, std::string const & b) {
  auto duration = readTime(a)->until(readTime(b));
  std::cout << "duration: " << duration->toString().str() << "\nseconds: " << duration->seconds << "\n";
}
// end snippet

// An argument as an int, or false if it isn't one.
static bool number(std::string const & text, int & out) {
  char * end = nullptr;
  long n = std::strtol(text.c_str(), &end, 10);
  out = static_cast<int>(n);
  return !text.empty() && *end == '\0';
}

int main(int argc, char ** argv) {
  std::vector<std::string> args(argv + 1, argv + argc);
  std::string command = args.empty() ? "" : args[0];
  int a = 0, b = 0;
  try {
    if (command == "at" && args.size() >= 3) {
      at(args[1], std::vector<std::string>(args.begin() + 2, args.end()));
    } else if (command == "transitions" && args.size() == 3 && number(args[2], a)) {
      yearTransitions(args[1], a);
    } else if (command == "month" && args.size() == 4 && number(args[2], a) && number(args[3], b)) {
      month(args[1], a, b);
    } else if (command == "read" && args.size() == 2) {
      read(args[1]);
    } else if (command == "between" && args.size() == 3) {
      between(args[1], args[2]);
    } else {
      std::cerr << usage;
      return 2;
    }
  } catch (Mistake const & mistake) {
    std::cout.flush();
    std::cerr << "sol: " << mistake.error->get_message().str() << "\n";
    // Where in the text, in code points.
    auto error = std::dynamic_pointer_cast<InvalidTimeText>(mistake.error);
    if (error && !mistake.text.empty()) {
      std::cerr << "  " << mistake.text << "\n  " << std::string(error->position, ' ') << "^\n";
    }
    return 2;
  }
  return 0;
}
