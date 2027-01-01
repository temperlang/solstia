# Site plan

Solstia's site, like Geodessa's and Rootling's: one static page, built
by `site/build.py`, no dependencies in the page, every number on it
from Solstia itself, and the same answers shown in all seven languages.

## The tour

`demos/tour/` has one small command, `sol`, in C++, C#, Java,
JavaScript, Lua, Python, and Rust. `demos/run.py` runs each on the same
command lines and fails unless every transcript is exactly
`demos/tour/expected.txt`, as Geodessa's does:

- `sol at TIME ZONE...`: an instant (RFC 3339) or a zoned date-time
  (RFC 9557) in each zone, with its abbreviation.
- `sol transitions ZONE YEAR`: each change of offset that year, as the
  wall clock sees it, gap or overlap.
- `sol month ZONE YEAR MONTH`: a month's calendar there, days that
  aren't 24 hours long marked, each day's length, and the month's
  transitions.
- `sol read TEXT`: what the text is (zoned, offset date-time, plain
  date-time, date, or duration), its parts, or the mistake and where.
- `sol between A B`: the exact duration between two times.

## Sections

1. **The opening: the world's clocks.** A map of the time zone bands
   and a converter: pick an instant (now, or typed), pick zones by
   clicking the map or from a list, and see the instant in each zone as
   `sol at` prints it.
2. **The calendar.** A month in a chosen zone, as a grid: DST days
   marked with their lengths (23 hours in New York's March, 23½ on Lord
   Howe Island, none for Samoa's 30 December 2011), the month's
   transitions beneath, as `sol month` prints them.
3. **Reading text.** A box that reads any of Solstia's forms as
   `sol read` does, live, with the mistake and where.
4. **Vast time.** Dates billions of years out, exact to the
   nanosecond: 13.8 billion years ago in seconds, the weekday of a date
   five billion years on, London's transitions in the year
   1,000,000,000 by today's rule (the rule is a guess that far out, and
   the page says so).
5. **The tour**, in tabs per language (Python first), with its output.
6. **Get started**, per language.

## The map

- **Bands** are Natural Earth's time zones (`ne_10m_time_zones`,
  public domain, from `nvkelso/natural-earth-vector` at the commit
  Geodessa pins), with coastlines from its 110m set. They're
  approximate standard-time bands as of about 2012, not tz zones: no
  DST, and some are out of date (Venezuela's -04:30 ended in 2016).
- **Packed small** by `scripts/mapdata.py`: rings simplified
  (Douglas-Peucker, 0.2°), rounded to 0.1°, and delta-encoded, into
  `site/data/zones-map.json`, fetched once the page has drawn.
- **Clicks to tz ids, honestly:** a click gives the band's nominal
  offset and its Natural Earth place names, and the nearest tz zones
  by their principal city's coordinates (`zone1970.tab`, from the tz
  release Solstia bundles), each with its real offset at the chosen
  instant from Solstia. The page says the nearest city's zone isn't
  always the zone you're in. Cities show as dots; picking a zone from
  the list highlights its city.

## In the browser

The page loads Solstia's JavaScript build through an import map, as
Geodessa's does: Solstia, its tz data, and Temper's runtime are 321 KB,
66 KB gzipped, as the build prints. They load as modules after the
page's first paint, and what shows before they run is the build's own
output, so they aren't lazy-loaded further for now. The map's data is
78 KB (28 KB gzipped), fetched once the script runs.

## What's tested

- The tour: every language's transcript must be `expected.txt`
  (`demos/run.py`).
- The page: `site/sol.js` is the tour's `sol` for the page. The build
  runs it in Node on the built page's files for every command line in
  `demos/run.py`, and fails unless each matches the transcript. The
  map's, calendar's, and reader's output on the page comes from those
  same functions. Snippets on the page are the tours' own lines.
- The page's scripts type-check (TypeScript, `// @ts-check`).

## Next

- Day and night shading on the map for the chosen instant.
- A zone's full history as a timeline (offsets since LMT).
- Period arithmetic, week dates, and recurrence demos as phases 3 and
  5 land.
- Lazy-loading the zone data, if Solstia gains a way to split it.
