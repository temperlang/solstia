//! A tour of Solstia, from Rust: `sol`, a small command about time.
//!
//! Given an instant or a zoned date-time and some tz ids, `sol at` prints
//! the instant in each zone. `sol transitions` prints a zone's changes of
//! offset in a year, `sol month` a month's calendar there, with the days
//! that aren't 24 hours long, `sol read` what some text is, and `sol
//! between` the exact duration between two times.
//!
//! The same program exists for each language Solstia supports, and they
//! all print the same text for the same arguments. See demos/README.md for
//! how to run them.

use std::process::ExitCode;

use solstia::{
    days_in_month, epoch_day, is_leap_year, parse_duration, parse_instant, parse_offset_date_time, parse_plain_date,
    parse_plain_date_time, parse_zoned_date_time, Duration, Instant, PlainDate, PlainDateTime, SolstiaError, TimeZone,
};

const USAGE: &str = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n";
const MONTHS: [&str; 12] = [
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
];
const WEEKDAYS: [&str; 7] = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/// A Solstia error, and the text it was reading, if any.
struct Mistake {
    error: SolstiaError,
    text: Option<String>,
}

impl From<SolstiaError> for Mistake {
    fn from(error: SolstiaError) -> Mistake {
        Mistake { error, text: None }
    }
}

/// Tags a Solstia error with the text it was reading.
fn in_text<T>(result: Result<T, SolstiaError>, text: &str) -> Result<T, Mistake> {
    result.map_err(|error| Mistake { error, text: Some(text.to_string()) })
}

/// 0 for Monday to 6 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
fn weekday_number(date: PlainDate) -> usize {
    (epoch_day(date) + 3).rem_euclid(7) as usize
}

fn one_nanosecond() -> Duration {
    Duration::of_nanoseconds(1)
}

// snippet: at
/// An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
fn read_time(text: &str) -> Result<Instant, Mistake> {
    let instant =
        if text.contains('[') { parse_zoned_date_time(text, None).map(|zoned| zoned.instant()) } else { parse_instant(text) };
    in_text(instant, text)
}

fn at(time: &str, ids: &[String]) -> Result<(), Mistake> {
    let instant = read_time(time)?;
    let zones = ids.iter().map(|id| TimeZone::from_id(id.as_str())).collect::<Result<Vec<_>, _>>()?;
    println!("{instant}");
    for zone in zones {
        let zoned = instant.to_zoned_date_time(zone)?;
        println!("{zoned} {}", zoned.abbreviation());
    }
    Ok(())
}
// end snippet

// snippet: transitions
/// Each change of offset from `start` up to `end`, as the wall clock sees
/// it: a gap when it jumps ahead, an overlap when it goes back.
fn transitions(zone: &TimeZone, start: Instant, end: Instant) -> Result<Vec<String>, SolstiaError> {
    let mut lines = Vec::new();
    let mut next = zone.next_transition(start.minus(one_nanosecond())?);
    while let Some(t) = next.filter(|t| Instant::compare(t.clone(), end.clone()) < 0) {
        let just_before = t.minus(one_nanosecond())?;
        let (before, after) = (zone.offset_at(just_before.clone()), zone.offset_at(t.clone()));
        let change = after.seconds() - before.seconds();
        let kind = if change > 0 { "gap" } else { "overlap" };
        lines.push(format!(
            "{t}: {} {} becomes {} {}, a {} {kind}",
            t.to_offset_date_time(before)?,
            zone.abbreviation_at(just_before),
            t.to_offset_date_time(after)?,
            zone.abbreviation_at(t.clone()),
            Duration::new(i64::from(change.abs()), None)?,
        ));
        next = zone.next_transition(t);
    }
    Ok(lines)
}
// end snippet

fn start_of_year(zone: &TimeZone, year: i32) -> Result<Instant, SolstiaError> {
    Ok(PlainDateTime::ymd_hms(year, 1, 1, 0, 0, None, None)?.at_zone(zone.clone(), None)?.instant())
}

fn year_transitions(id: &str, year: i32) -> Result<(), Mistake> {
    let zone = TimeZone::from_id(id)?;
    let start = start_of_year(&zone, year)?;
    println!("{id} in {year}, from {} {}", zone.offset_at(start.clone()), zone.abbreviation_at(start.clone()));
    let lines = transitions(&zone, start, start_of_year(&zone, year + 1)?)?;
    println!("{}", if lines.is_empty() { "no transitions".to_string() } else { lines.join("\n") });
    Ok(())
}

// snippet: month
fn month(id: &str, year: i32, month: i32) -> Result<(), Mistake> {
    let zone = TimeZone::from_id(id)?;
    let first = PlainDate::ymd(year, month, 1)?;
    let days = days_in_month(i64::from(year), month);
    // Each day starts at its first instant there, midnight, or when a gap
    // at midnight ends; a skipped day starts when the next one does.
    let mut starts = Vec::new();
    for k in 0..=days {
        starts.push(PlainDateTime::new(first.plus_days(k)?, None).at_zone(zone.clone(), None)?.instant());
    }
    let lengths: Vec<Duration> = starts.windows(2).map(|pair| pair[0].until(pair[1].clone())).collect();
    println!("{} {year} in {id}", MONTHS[month as usize - 1]);
    println!(" Mo  Tu  We  Th  Fr  Sa  Su");
    let mut cells = vec!["    ".to_string(); weekday_number(first.clone())];
    for (k, length) in lengths.iter().enumerate() {
        cells.push(match length.seconds() {
            0 => " -- ".to_string(),
            86400 => format!(" {:2} ", k + 1),
            _ => format!(" {:2}*", k + 1),
        });
    }
    for row in cells.chunks(7) {
        println!("{}", row.concat().trim_end());
    }
    for (k, length) in lengths.iter().enumerate() {
        if length.seconds() != 86400 {
            let date = first.plus_days(k as i32)?;
            if length.seconds() == 0 { println!("{date} is skipped") } else { println!("{date} lasts {length}") }
        }
    }
    for line in transitions(&zone, starts[0].clone(), starts[days as usize].clone())? {
        println!("{line}");
    }
    Ok(())
}
// end snippet

// snippet: read
/// What the text is, tried as each kind it could be.
fn read(text: &str) -> Result<(), Mistake> {
    if text.contains('[') {
        let zoned = in_text(parse_zoned_date_time(text, None), text)?;
        println!("zoned date-time: {zoned}\ninstant: {}\nabbreviation: {}", zoned.instant(), zoned.abbreviation());
    } else if text.trim_start_matches(['+', '-']).starts_with(['P', 'p']) {
        let duration = in_text(parse_duration(text), text)?;
        println!("duration: {duration}\nseconds: {}, nanoseconds: {}", duration.seconds(), duration.nanos());
    } else {
        let first_error = match parse_offset_date_time(text) {
            Ok(seen) => {
                let instant = in_text(seen.to_instant(), text)?;
                println!("offset date-time: {seen}\ninstant: {instant}\nepoch seconds: {}", instant.seconds());
                return Ok(());
            }
            Err(error) => error,
        };
        if let Ok(plain) = parse_plain_date_time(text) {
            println!("plain date-time: {plain}\nweekday: {}", WEEKDAYS[weekday_number(plain.date())]);
            return Ok(());
        }
        // The mistake as a date-time with its offset, the fullest form.
        let date = in_text(parse_plain_date(text).map_err(|_| first_error), text)?;
        println!("plain date: {date}\nweekday: {}\nepoch day: {}", WEEKDAYS[weekday_number(date.clone())], epoch_day(date.clone()));
        println!("leap year: {}", if is_leap_year(date.year()) { "yes" } else { "no" });
    }
    Ok(())
}
// end snippet

// snippet: between
fn between(a: &str, b: &str) -> Result<(), Mistake> {
    let duration = read_time(a)?.until(read_time(b)?);
    println!("duration: {duration}\nseconds: {}", duration.seconds());
    Ok(())
}
// end snippet

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let number = |i: usize| args[i].parse::<i32>().ok();
    let result = match (args.first().map(String::as_str), args.len()) {
        (Some("at"), n) if n >= 3 => at(&args[1], &args[2..]),
        (Some("transitions"), 3) if number(2).is_some() => year_transitions(&args[1], number(2).unwrap()),
        (Some("month"), 4) if number(2).is_some() && number(3).is_some() => {
            month(&args[1], number(2).unwrap(), number(3).unwrap())
        }
        (Some("read"), 2) => read(&args[1]),
        (Some("between"), 3) => between(&args[1], &args[2]),
        _ => {
            eprint!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    let Err(mistake) = result else { return ExitCode::SUCCESS };
    eprintln!("sol: {}", mistake.error.message());
    // Where in the text, in code points.
    if let (SolstiaError::InvalidTimeText(error), Some(text)) = (&mistake.error, &mistake.text) {
        eprintln!("  {text}\n  {}^", " ".repeat(error.position() as usize));
    }
    ExitCode::from(2)
}
