// A tour of Solstia, from Java: `sol`, a small command about time.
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

import static solstia.SolstiaGlobal.daysInMonth;
import static solstia.SolstiaGlobal.epochDay;
import static solstia.SolstiaGlobal.isLeapYear;
import static solstia.SolstiaGlobal.parseDuration;
import static solstia.SolstiaGlobal.parseInstant;
import static solstia.SolstiaGlobal.parseOffsetDateTime;
import static solstia.SolstiaGlobal.parsePlainDate;
import static solstia.SolstiaGlobal.parsePlainDateTime;
import static solstia.SolstiaGlobal.parseZonedDateTime;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import solstia.Duration;
import solstia.Instant;
import solstia.InvalidTimeText;
import solstia.OffsetDateTime;
import solstia.PlainDate;
import solstia.PlainDateTime;
import solstia.SolstiaException;
import solstia.TimeZone;
import solstia.UtcOffset;
import solstia.ZonedDateTime;

public final class Tour {
    static final String USAGE = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
    static final String[] MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
    static final String[] WEEKDAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
    static final Duration ONE_NANOSECOND = Duration.ofNanoseconds(1);

    /** A Solstia error, and the text it was reading. */
    @SuppressWarnings("serial")
    static final class Mistake extends RuntimeException {
        final SolstiaException error;
        final String text;

        Mistake(SolstiaException error, String text) {
            this.error = error;
            this.text = text;
        }
    }

    /** 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday. */
    static int weekdayNumber(PlainDate date) {
        return (int) Math.floorMod(epochDay(date) + 3, 7L);
    }

    // snippet: at
    /** An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets. */
    static Instant readTime(String text) {
        try {
            return text.contains("[") ? parseZonedDateTime(text).instant : parseInstant(text);
        } catch (SolstiaException error) {
            throw new Mistake(error, text);
        }
    }

    static void at(String time, List<String> ids) {
        Instant instant = readTime(time);
        List<TimeZone> zones = new ArrayList<>();
        for (String id : ids) zones.add(TimeZone.fromId(id));
        System.out.println(instant);
        for (TimeZone zone : zones) {
            ZonedDateTime zoned = instant.toZonedDateTime(zone);
            System.out.println(zoned + " " + zoned.abbreviation);
        }
    }
    // end snippet

    // snippet: transitions
    /**
     * Each change of offset from `start` up to `end`, as the wall clock sees
     * it: a gap when it jumps ahead, an overlap when it goes back.
     */
    static List<String> transitions(TimeZone zone, Instant start, Instant end) {
        List<String> lines = new ArrayList<>();
        for (Instant t = zone.nextTransition(start.minus(ONE_NANOSECOND)); t != null && Instant.compare(t, end) < 0;
                t = zone.nextTransition(t)) {
            Instant justBefore = t.minus(ONE_NANOSECOND);
            UtcOffset before = zone.offsetAt(justBefore);
            UtcOffset after = zone.offsetAt(t);
            int change = after.seconds - before.seconds;
            lines.add(t + ": " + t.toOffsetDateTime(before) + " " + zone.abbreviationAt(justBefore) + " becomes "
                    + t.toOffsetDateTime(after) + " " + zone.abbreviationAt(t) + ", a " + new Duration(Math.abs(change))
                    + (change > 0 ? " gap" : " overlap"));
        }
        return lines;
    }
    // end snippet

    static Instant startOfYear(TimeZone zone, int year) {
        return PlainDateTime.ymdHms(year, 1, 1, 0, 0).atZone(zone).instant;
    }

    static void yearTransitions(String id, int year) {
        TimeZone zone = TimeZone.fromId(id);
        Instant start = startOfYear(zone, year);
        System.out.println(id + " in " + year + ", from " + zone.offsetAt(start) + " " + zone.abbreviationAt(start));
        List<String> lines = transitions(zone, start, startOfYear(zone, year + 1));
        System.out.println(lines.isEmpty() ? "no transitions" : String.join("\n", lines));
    }

    // snippet: month
    static void month(String id, int year, int month) {
        TimeZone zone = TimeZone.fromId(id);
        PlainDate first = PlainDate.ymd(year, month, 1);
        int days = daysInMonth(year, month);
        // Each day starts at its first instant there, midnight, or when a gap
        // at midnight ends; a skipped day starts when the next one does.
        List<Instant> starts = new ArrayList<>();
        for (int k = 0; k <= days; k++) starts.add(new PlainDateTime(first.plusDays(k)).atZone(zone).instant);
        List<Duration> lengths = new ArrayList<>();
        for (int k = 0; k < days; k++) lengths.add(starts.get(k).until(starts.get(k + 1)));
        System.out.println(MONTHS[month - 1] + " " + year + " in " + id);
        System.out.println(" Mo  Tu  We  Th  Fr  Sa  Su");
        List<String> cells = new ArrayList<>();
        for (int k = 0; k < weekdayNumber(first); k++) cells.add("    ");
        for (int k = 0; k < days; k++) {
            long seconds = lengths.get(k).seconds;
            cells.add(seconds == 0 ? " -- " : String.format(" %2d%s", k + 1, seconds == 86400 ? " " : "*"));
        }
        for (int row = 0; row < cells.size(); row += 7) {
            System.out.println(String.join("", cells.subList(row, Math.min(row + 7, cells.size()))).stripTrailing());
        }
        for (int k = 0; k < days; k++) {
            long seconds = lengths.get(k).seconds;
            if (seconds == 86400) continue;
            PlainDate date = first.plusDays(k);
            System.out.println(seconds == 0 ? date + " is skipped" : date + " lasts " + lengths.get(k));
        }
        for (String line : transitions(zone, starts.get(0), starts.get(days))) System.out.println(line);
    }
    // end snippet

    // snippet: read
    /** What the text is, tried as each kind it could be. */
    static void read(String text) {
        try {
            if (text.contains("[")) {
                ZonedDateTime zoned = parseZonedDateTime(text);
                System.out.println("zoned date-time: " + zoned + "\ninstant: " + zoned.instant + "\nabbreviation: " + zoned.abbreviation);
            } else if (text.matches("[+-]?[Pp].*")) {
                Duration duration = parseDuration(text);
                System.out.println("duration: " + duration + "\nseconds: " + duration.seconds + ", nanoseconds: " + duration.nanos);
            } else {
                readDateTime(text);
            }
        } catch (SolstiaException error) {
            throw new Mistake(error, text);
        }
    }

    static void readDateTime(String text) {
        SolstiaException firstError;
        try {
            OffsetDateTime seen = parseOffsetDateTime(text);
            Instant instant = seen.toInstant();
            System.out.println("offset date-time: " + seen + "\ninstant: " + instant + "\nepoch seconds: " + instant.seconds);
            return;
        } catch (SolstiaException error) {
            firstError = error;
        }
        try {
            PlainDateTime plain = parsePlainDateTime(text);
            System.out.println("plain date-time: " + plain + "\nweekday: " + WEEKDAYS[weekdayNumber(plain.date)]);
            return;
        } catch (SolstiaException error) {
            // Maybe a date.
        }
        PlainDate date;
        try {
            date = parsePlainDate(text);
        } catch (SolstiaException error) {
            // The mistake as a date-time with its offset, the fullest form.
            throw firstError;
        }
        System.out.println("plain date: " + date + "\nweekday: " + WEEKDAYS[weekdayNumber(date)] + "\nepoch day: " + epochDay(date));
        System.out.println("leap year: " + (isLeapYear(date.year) ? "yes" : "no"));
    }
    // end snippet

    // snippet: between
    static void between(String a, String b) {
        Duration duration = readTime(a).until(readTime(b));
        System.out.println("duration: " + duration + "\nseconds: " + duration.seconds);
    }
    // end snippet

    static int run(String[] args) {
        String command = args.length > 0 ? args[0] : "";
        try {
            if (command.equals("at") && args.length >= 3) {
                at(args[1], Arrays.asList(args).subList(2, args.length));
            } else if (command.equals("transitions") && args.length == 3) {
                yearTransitions(args[1], Integer.parseInt(args[2]));
            } else if (command.equals("month") && args.length == 4) {
                month(args[1], Integer.parseInt(args[2]), Integer.parseInt(args[3]));
            } else if (command.equals("read") && args.length == 2) {
                read(args[1]);
            } else if (command.equals("between") && args.length == 3) {
                between(args[1], args[2]);
            } else {
                System.err.print(USAGE);
                return 2;
            }
        } catch (NumberFormatException error) {
            System.err.print(USAGE);
            return 2;
        } catch (Mistake mistake) {
            return fail(mistake.error, mistake.text);
        } catch (SolstiaException error) {
            return fail(error, null);
        }
        return 0;
    }

    static int fail(SolstiaException error, String text) {
        System.out.flush();
        System.err.println("sol: " + error.getMessage());
        // Where in the text, in code points.
        if (error instanceof InvalidTimeText && text != null) {
            System.err.println("  " + text + "\n  " + " ".repeat(((InvalidTimeText) error).position) + "^");
        }
        return 2;
    }

    public static void main(String[] args) {
        System.exit(run(args));
    }
}
