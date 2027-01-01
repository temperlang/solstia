// A tour of Solstia, from C#: `sol`, a small command about time.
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

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using Solstia;
using static Solstia.SolstiaGlobal;
// Solstia's, not System's.
using Duration = Solstia.Duration;
using Instant = Solstia.Instant;
using TimeZone = Solstia.TimeZone;

const string usage = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
string[] months = { "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December" };
string[] weekdays = { "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
var oneNanosecond = Duration.OfNanoseconds(1);

// Prints UTF-8, whatever the console's encoding.
Console.OutputEncoding = new UTF8Encoding(false);
var stderr = new System.IO.StreamWriter(Console.OpenStandardError(), new UTF8Encoding(false)) { AutoFlush = true };
void Print(string line) => Console.Out.Write(line + "\n");

// 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
static int WeekdayNumber(PlainDate date) => (int)(((EpochDay(date) + 3) % 7 + 7) % 7);

// Calls `f`, with a Solstia error as a mistake in `text`.
static T Reading<T>(string text, Func<T> f)
{
    try
    {
        return f();
    }
    catch (SolstiaException error)
    {
        throw new Mistake(error, text);
    }
}

// snippet: at
// An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
Instant ReadTime(string text) =>
    Reading(text, () => text.Contains('[') ? ParseZonedDateTime(text).Instant : ParseInstant(text));

void At(string time, IEnumerable<string> ids)
{
    var instant = ReadTime(time);
    var zones = ids.Select(TimeZone.FromId).ToList();
    Print(instant.ToString());
    foreach (var zone in zones)
    {
        var zoned = instant.ToZonedDateTime(zone);
        Print($"{zoned} {zoned.Abbreviation}");
    }
}
// end snippet

// snippet: transitions
// Each change of offset from `start` up to `end`, as the wall clock sees
// it: a gap when it jumps ahead, an overlap when it goes back.
List<string> Transitions(TimeZone zone, Instant start, Instant end)
{
    var lines = new List<string>();
    for (var t = zone.NextTransition(start.Minus(oneNanosecond)); t != null && Instant.Compare(t, end) < 0; t = zone.NextTransition(t))
    {
        var justBefore = t.Minus(oneNanosecond);
        var (before, after) = (zone.OffsetAt(justBefore), zone.OffsetAt(t));
        var change = after.Seconds - before.Seconds;
        var kind = change > 0 ? "gap" : "overlap";
        lines.Add($"{t}: {t.ToOffsetDateTime(before)} {zone.AbbreviationAt(justBefore)} becomes "
            + $"{t.ToOffsetDateTime(after)} {zone.AbbreviationAt(t)}, a {new Duration(Math.Abs(change))} {kind}");
    }
    return lines;
}
// end snippet

Instant StartOfYear(TimeZone zone, int year) => PlainDateTime.YmdHms(year, 1, 1, 0, 0).AtZone(zone).Instant;

void YearTransitions(string id, int year)
{
    var zone = TimeZone.FromId(id);
    var start = StartOfYear(zone, year);
    Print($"{id} in {year}, from {zone.OffsetAt(start)} {zone.AbbreviationAt(start)}");
    var lines = Transitions(zone, start, StartOfYear(zone, year + 1));
    Print(lines.Count > 0 ? string.Join("\n", lines) : "no transitions");
}

// snippet: month
void Month(string id, int year, int month)
{
    var zone = TimeZone.FromId(id);
    var first = PlainDate.Ymd(year, month, 1);
    var days = DaysInMonth(year, month);
    // Each day starts at its first instant there, midnight, or when a gap
    // at midnight ends; a skipped day starts when the next one does.
    var starts = Enumerable.Range(0, days + 1).Select(k => new PlainDateTime(first.PlusDays(k)).AtZone(zone).Instant).ToList();
    var lengths = Enumerable.Range(0, days).Select(k => starts[k].Until(starts[k + 1])).ToList();
    Print($"{months[month - 1]} {year} in {id}");
    Print(" Mo  Tu  We  Th  Fr  Sa  Su");
    var cells = Enumerable.Repeat("    ", WeekdayNumber(first)).ToList();
    for (var k = 0; k < days; k++)
    {
        var seconds = lengths[k].Seconds;
        cells.Add(seconds == 0 ? " -- " : $" {k + 1,2}{(seconds == 86400 ? " " : "*")}");
    }
    for (var row = 0; row < cells.Count; row += 7)
    {
        Print(string.Concat(cells.Skip(row).Take(7)).TrimEnd());
    }
    for (var k = 0; k < days; k++)
    {
        var seconds = lengths[k].Seconds;
        if (seconds == 86400) continue;
        var date = first.PlusDays(k);
        Print(seconds == 0 ? $"{date} is skipped" : $"{date} lasts {lengths[k]}");
    }
    foreach (var line in Transitions(zone, starts[0], starts[days])) Print(line);
}
// end snippet

// snippet: read
// What the text is, tried as each kind it could be.
void Read(string text) => Reading(text, () =>
{
    if (text.Contains('['))
    {
        var zoned = ParseZonedDateTime(text);
        Print($"zoned date-time: {zoned}\ninstant: {zoned.Instant}\nabbreviation: {zoned.Abbreviation}");
    }
    else if (text.TrimStart('+', '-').StartsWith("P", StringComparison.OrdinalIgnoreCase))
    {
        var duration = ParseDuration(text);
        Print($"duration: {duration}\nseconds: {duration.Seconds}, nanoseconds: {duration.Nanos}");
    }
    else
    {
        ReadDateTime(text);
    }
    return 0;
});

void ReadDateTime(string text)
{
    SolstiaException firstError;
    try
    {
        var seen = ParseOffsetDateTime(text);
        var instant = seen.ToInstant();
        Print($"offset date-time: {seen}\ninstant: {instant}\nepoch seconds: {instant.Seconds}");
        return;
    }
    catch (SolstiaException error)
    {
        firstError = error;
    }
    try
    {
        var plain = ParsePlainDateTime(text);
        Print($"plain date-time: {plain}\nweekday: {weekdays[WeekdayNumber(plain.Date)]}");
        return;
    }
    catch (SolstiaException)
    {
        // Maybe a date.
    }
    PlainDate date;
    try
    {
        date = ParsePlainDate(text);
    }
    catch (SolstiaException)
    {
        // The mistake as a date-time with its offset, the fullest form.
        throw firstError;
    }
    Print($"plain date: {date}\nweekday: {weekdays[WeekdayNumber(date)]}\nepoch day: {EpochDay(date)}");
    Print($"leap year: {(IsLeapYear(date.Year) ? "yes" : "no")}");
}
// end snippet

// snippet: between
void Between(string a, string b)
{
    var duration = ReadTime(a).Until(ReadTime(b));
    Print($"duration: {duration}\nseconds: {duration.Seconds}");
}
// end snippet

static bool Number(string text, out int n) => int.TryParse(text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out n);

var command = args.Length > 0 ? args[0] : "";
var status = 0;
try
{
    if (command == "at" && args.Length >= 3) At(args[1], args.Skip(2));
    else if (command == "transitions" && args.Length == 3 && Number(args[2], out var year)) YearTransitions(args[1], year);
    else if (command == "month" && args.Length == 4 && Number(args[2], out var y) && Number(args[3], out var m)) Month(args[1], y, m);
    else if (command == "read" && args.Length == 2) Read(args[1]);
    else if (command == "between" && args.Length == 3) Between(args[1], args[2]);
    else
    {
        stderr.Write(usage);
        status = 2;
    }
}
catch (Exception found) when (found is Mistake || found is SolstiaException)
{
    var (error, text) = found is Mistake mistake ? (mistake.Error, mistake.Text) : ((SolstiaException)found, null);
    stderr.Write($"sol: {error.Message}\n");
    // Where in the text, in code points.
    if (error is InvalidTimeText textError && text != null)
    {
        stderr.Write($"  {text}\n  {new string(' ', textError.Position)}^\n");
    }
    status = 2;
}
return status;

// A Solstia error, and the text it was reading.
sealed class Mistake : Exception
{
    public SolstiaException Error { get; }
    public string Text { get; }

    public Mistake(SolstiaException error, string text)
    {
        Error = error;
        Text = text;
    }
}
