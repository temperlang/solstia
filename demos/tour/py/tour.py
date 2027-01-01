"""A tour of Solstia, from Python: `sol`, a small command about time.

Given an instant or a zoned date-time and some tz ids, `sol at` prints
the instant in each zone. `sol transitions` prints a zone's changes of
offset in a year, `sol month` a month's calendar there, with the days
that aren't 24 hours long, `sol read` what some text is, and `sol
between` the exact duration between two times.

The same program exists for each language Solstia supports, and they
all print the same text for the same arguments. See demos/README.md for
how to run them.
"""

import sys

from solstia import (
    Duration,
    Instant,
    InvalidTimeText,
    PlainDate,
    PlainDateTime,
    SolstiaError,
    TimeZone,
    days_in_month,
    epoch_day,
    is_leap_year,
    parse_duration,
    parse_instant,
    parse_offset_date_time,
    parse_plain_date,
    parse_plain_date_time,
    parse_zoned_date_time,
)

USAGE = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ONE_NANOSECOND = Duration.of_nanoseconds(1)


class Mistake(Exception):
    """A Solstia error, and the text it was reading, if any."""

    def __init__(self, error: SolstiaError, text: str | None = None) -> None:
        self.error = error
        self.text = text


def weekday_number(date: PlainDate) -> int:
    """0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday."""
    return (epoch_day(date) + 3) % 7


def weekday(date: PlainDate) -> str:
    return WEEKDAYS[weekday_number(date)]


# snippet: at
def read_time(text: str) -> Instant:
    """An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets."""
    try:
        return parse_zoned_date_time(text).instant if "[" in text else parse_instant(text)
    except SolstiaError as error:
        raise Mistake(error, text)


def at(time: str, ids: list[str]) -> None:
    instant = read_time(time)
    zones = [TimeZone.from_id(id) for id in ids]
    print(instant)
    for zone in zones:
        zoned = instant.to_zoned_date_time(zone)
        print(f"{zoned} {zoned.abbreviation}")
# end snippet


# snippet: transitions
def transitions(zone: TimeZone, start: Instant, end: Instant) -> list[str]:
    """Each change of offset from `start` up to `end`, as the wall clock
    sees it: a gap when it jumps ahead, an overlap when it goes back."""
    lines = []
    t = zone.next_transition(start.minus(ONE_NANOSECOND))
    while t is not None and Instant.compare(t, end) < 0:
        just_before = t.minus(ONE_NANOSECOND)
        before, after = zone.offset_at(just_before), zone.offset_at(t)
        change = after.seconds - before.seconds
        kind = "gap" if change > 0 else "overlap"
        lines.append(
            f"{t}: {t.to_offset_date_time(before)} {zone.abbreviation_at(just_before)} becomes "
            f"{t.to_offset_date_time(after)} {zone.abbreviation_at(t)}, a {Duration(abs(change))} {kind}"
        )
        t = zone.next_transition(t)
    return lines
# end snippet


def start_of_year(zone: TimeZone, year: int) -> Instant:
    return PlainDateTime.ymd_hms(year, 1, 1, 0, 0).at_zone(zone).instant


def year_transitions(id: str, year: int) -> None:
    zone = TimeZone.from_id(id)
    start = start_of_year(zone, year)
    print(f"{id} in {year}, from {zone.offset_at(start)} {zone.abbreviation_at(start)}")
    lines = transitions(zone, start, start_of_year(zone, year + 1))
    print("\n".join(lines) if lines else "no transitions")


# snippet: month
def month(id: str, year: int, month: int) -> None:
    zone = TimeZone.from_id(id)
    first = PlainDate.ymd(year, month, 1)
    days = days_in_month(year, month)
    # Each day starts at its first instant there, midnight, or when a gap
    # at midnight ends; a skipped day starts when the next one does.
    starts = [PlainDateTime(first.plus_days(k)).at_zone(zone).instant for k in range(days + 1)]
    lengths = [starts[k].until(starts[k + 1]) for k in range(days)]
    print(f"{MONTHS[month - 1]} {year} in {id}")
    print(" Mo  Tu  We  Th  Fr  Sa  Su")
    cells = ["    "] * weekday_number(first)
    for k, length in enumerate(lengths):
        if length.seconds == 0:
            cells.append(" -- ")
        else:
            cells.append(f" {k + 1:2}{' ' if length.seconds == 86400 else '*'}")
    for row in range(0, len(cells), 7):
        print("".join(cells[row : row + 7]).rstrip())
    for k, length in enumerate(lengths):
        if length.seconds != 86400:
            date = first.plus_days(k)
            print(f"{date} is skipped" if length.seconds == 0 else f"{date} lasts {length}")
    for line in transitions(zone, starts[0], starts[days]):
        print(line)
# end snippet


# snippet: read
def read(text: str) -> None:
    """What the text is, tried as each kind it could be."""
    try:
        if "[" in text:
            zoned = parse_zoned_date_time(text)
            print(f"zoned date-time: {zoned}\ninstant: {zoned.instant}\nabbreviation: {zoned.abbreviation}")
        elif text.lstrip("+-")[:1] in ("P", "p"):
            duration = parse_duration(text)
            print(f"duration: {duration}\nseconds: {duration.seconds}, nanoseconds: {duration.nanos}")
        else:
            read_date_time(text)
    except SolstiaError as error:
        raise Mistake(error, text)


def read_date_time(text: str) -> None:
    try:
        seen = parse_offset_date_time(text)
        instant = seen.to_instant()
        print(f"offset date-time: {seen}\ninstant: {instant}\nepoch seconds: {instant.seconds}")
        return
    except SolstiaError as error:
        first_error = error
    try:
        plain = parse_plain_date_time(text)
        print(f"plain date-time: {plain}\nweekday: {weekday(plain.date)}")
        return
    except SolstiaError:
        pass
    try:
        date = parse_plain_date(text)
    except SolstiaError:
        # The mistake as a date-time with its offset, the fullest form.
        raise first_error
    print(f"plain date: {date}\nweekday: {weekday(date)}\nepoch day: {epoch_day(date)}")
    print(f"leap year: {'yes' if is_leap_year(date.year) else 'no'}")
# end snippet


# snippet: between
def between(a: str, b: str) -> None:
    duration = read_time(a).until(read_time(b))
    print(f"duration: {duration}\nseconds: {duration.seconds}")
# end snippet


def main() -> int:
    args = sys.argv[1:]
    command = args[0] if args else ""
    try:
        if command == "at" and len(args) >= 3:
            at(args[1], args[2:])
        elif command == "transitions" and len(args) == 3:
            year_transitions(args[1], int(args[2]))
        elif command == "month" and len(args) == 4:
            month(args[1], int(args[2]), int(args[3]))
        elif command == "read" and len(args) == 2:
            read(args[1])
        elif command == "between" and len(args) == 3:
            between(args[1], args[2])
        else:
            sys.stderr.write(USAGE)
            return 2
    except (Mistake, SolstiaError) as found:
        mistake = found if isinstance(found, Mistake) else Mistake(found)
        sys.stderr.write(f"sol: {mistake.error.message}\n")
        # Where in the text, in code points.
        if isinstance(mistake.error, InvalidTimeText) and mistake.text is not None:
            sys.stderr.write(f"  {mistake.text}\n  {' ' * mistake.error.position}^\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
