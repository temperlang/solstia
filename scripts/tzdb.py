# /// script
# requires-python = ">=3.11"
# ///
"""Generate Solstia's time zone tables and their oracle tests.

    make -C TZDIR zic
    uv run scripts/tzdb.py --tz TZDIR

TZDIR is a checkout of github.com/eggert/tz at the release CI pins. The
script compiles the default build (every zone and link, no backzone) with
that release's own zic into slim TZif files, then writes:

- src/tzdb.temper.md: each zone's offsets, abbreviations, transitions, and
  final POSIX rule, packed into short strings (see "Encoding" below).
- src/tzdb-oracle.temper.md: test cases whose expectations come from
  Python's zoneinfo reading the same TZif files: every transition and
  rule change through 2040 at -1 s, 0, and +1 s, the wall times at each
  gap's and overlap's edges, sampled instants and wall times across
  1800 to 2100, before the first transition, and in the far future
  (by the rules' 400-year period, since Python's years end at 9999).
  Since every change before 2041 is there at -1 s and 0, the tests also
  check each case's next and previous transitions against them.

Only the standard library; the output is the same bytes on Python 3.11
and later.

Encoding: each number is a varint of base-64 digits from the alphabet
A-Z a-z 0-9 - _, five bits each, low bits first, digits 32 and up
continuing. Signed numbers are zigzagged. Times and offsets are
"flagged": a multiple of 60 is its minutes times 2, anything else its
seconds times 2 plus 1. A zone is:

    types; then per type: flagged offset, abbreviation index
    transitions; per transition: flagged time (the first signed, from
      the epoch; the rest the positive gap from the one before), type
    rule: 0 for none, or 1 + the standard type; then 0 for no daylight
      time, or 1 + the daylight type, the start (month, week, weekday as
      (m-1)*35+(w-1)*7+d) and flagged signed local time, and the end.
"""

import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SOURCES = [
    "africa", "antarctica", "asia", "australasia", "europe", "northamerica",
    "southamerica", "etcetera", "backward", "factory",
]
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
EPOCH = datetime(1970, 1, 1)
EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)
# 400 Gregorian years, after which weekdays and leap days repeat.
CYCLE = 146097 * 86400
YEAR = 31556952  # an average Gregorian year, in seconds
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Encoding


def varint(n, out):
    assert n >= 0
    while True:
        d = n & 31
        n >>= 5
        if n:
            out.append(ALPHABET[d | 32])
        else:
            out.append(ALPHABET[d])
            return


def zigzag(n):
    return n * 2 if n >= 0 else -n * 2 - 1


def flagged(n):
    """A non-negative count of seconds, as minutes where it's whole ones."""
    return n // 60 * 2 if n % 60 == 0 else n * 2 + 1


def flagged_signed(n):
    return zigzag(n // 60) * 2 if n % 60 == 0 else zigzag(n) * 2 + 1


# Reading the data


def names(tz):
    zones, links = [], {}
    for f in SOURCES:
        for line in open(os.path.join(tz, f), encoding="utf-8"):
            p = line.split("#", 1)[0].split()
            if not p:
                continue
            if p[0] == "Zone":
                zones.append(p[1])
            elif p[0] == "Link":
                links[p[2]] = p[1]
    for name, target in links.items():
        while target in links:
            target = links[target]
        links[name] = target
        assert target in zones, name
    return zones, links


def tzif(path):
    d = open(path, "rb").read()
    assert d[:4] == b"TZif" and d[4] >= ord("2"), path

    def counts(o):
        return struct.unpack_from(">6l", d, o + 20)

    isut, isstd, leap, tim, typ, ch = counts(0)
    o = 44 + tim * 5 + typ * 6 + ch + leap * 8 + isstd + isut
    assert d[o:o + 4] == b"TZif"
    isut, isstd, leap, tim, typ, ch = counts(o)
    assert leap == 0
    o += 44
    times = list(struct.unpack_from(f">{tim}q", d, o))
    o += tim * 8
    idx = list(d[o:o + tim])
    o += tim
    raw = [struct.unpack_from(">lBB", d, o + 6 * k) for k in range(typ)]
    o += typ * 6
    chars = d[o:o + ch]
    o += ch + isstd + isut
    assert d[o:o + 1] == b"\n" and d.endswith(b"\n")
    footer = d[o + 1:-1].decode()
    types = [(u, dst, chars[a:chars.index(b"\0", a)].decode()) for u, dst, a in raw]
    return times, idx, types, footer


POSIX_NAME = r"(<[^>]*>|[A-Za-z]+)"
POSIX_TIME = r"([+-]?\d+(?::\d+(?::\d+)?)?)"
POSIX_RULE = r"M(\d+)\.(\d)\.(\d)(?:/" + POSIX_TIME + r")?"
POSIX = re.compile(
    POSIX_NAME + POSIX_TIME + "(?:" + POSIX_NAME + POSIX_TIME + "?,"
    + POSIX_RULE + "," + POSIX_RULE + ")?$"
)


def seconds(text):
    sign = -1 if text.startswith("-") else 1
    parts = [int(p) for p in text.lstrip("+-").split(":")]
    parts += [0] * (3 - len(parts))
    return sign * (parts[0] * 3600 + parts[1] * 60 + parts[2])


def posix(footer):
    """The final rule: (std offset, abbr), and daylight with its rules, or None."""
    m = POSIX.match(footer)
    assert m, f"unsupported rule {footer!r}"
    g = m.groups()
    abbr = lambda s: s.strip("<>")
    std = (-seconds(g[1]), abbr(g[0]))
    if g[2] is None:
        return std, None
    dst_off = -seconds(g[3]) if g[3] else std[0] + 3600

    def rule(m_, w, d, t):
        return int(m_), int(w), int(d), seconds(t) if t else 7200

    return std, ((dst_off, abbr(g[2])), rule(*g[4:8]), rule(*g[8:12]))


def zone_record(times, idx, types, footer):
    """Types in the order they're first used, type 0 first, and the rule."""
    std, dst = posix(footer)
    order = list(dict.fromkeys([0] + idx))
    kept = [(types[i][0], types[i][2]) for i in order]
    remap = {i: k for k, i in enumerate(order)}

    def type_of(t):
        if t not in kept:
            kept.append(t)
        return kept.index(t)

    rule = [type_of(std)]
    if dst:
        (dst_type, start, end) = dst
        rule += [type_of(dst_type), start, end]
    assert types[0][1] == 0, "type 0 isn't standard time"
    return kept, [(t, remap[i]) for t, i in zip(times, idx)], rule


def encode_zone(rec, abbr_index):
    kept, trans, rule = rec
    out = []
    varint(len(kept), out)
    for off, abbr in kept:
        varint(flagged_signed(off), out)
        varint(abbr_index[abbr], out)
    varint(len(trans), out)
    prev = None
    for t, i in trans:
        if prev is None:
            varint(flagged_signed(t), out)
        else:
            assert t > prev
            varint(flagged(t - prev), out)
        varint(i, out)
        prev = t
    varint(1 + rule[0], out)
    if len(rule) == 1:
        varint(0, out)
    else:
        varint(1 + rule[1], out)
        for m, w, d, t in rule[2:]:
            varint((m - 1) * 35 + (w - 1) * 7 + d, out)
            varint(flagged_signed(t), out)
    return "".join(out)


# The oracle: Python's zoneinfo on the same files


class Oracle:
    def __init__(self, path, key):
        with open(path, "rb") as f:
            self.zone = ZoneInfo.from_file(f, key=key)

    def at(self, t):
        """(offset, abbreviation) at instant t, years 1 to 9999."""
        dt = (EPOCH_UTC + timedelta(seconds=t)).astimezone(self.zone)
        return int(dt.utcoffset().total_seconds()), dt.tzname()

    def wall(self, w):
        """Offsets for wall time w with fold 0 and 1, and how many instants it has."""
        dt = EPOCH + timedelta(seconds=w)
        o0 = int(dt.replace(tzinfo=self.zone, fold=0).utcoffset().total_seconds())
        o1 = int(dt.replace(tzinfo=self.zone, fold=1).utcoffset().total_seconds())
        valid = sorted({w - o for o in (o0, o1) if self.at(w - o)[0] == o})
        if not valid:
            # Skipped: earlier is the offset after, later the one before.
            return 0, o1, o0
        if len(valid) == 1:
            assert valid[0] == w - o0, (w, o0, o1)
            return 1, o0, o0
        assert valid[0] == w - o0, (w, o0, o1)
        return 2, w - valid[0], w - valid[1]

    def changes(self, start, end):
        """Each instant in [start, end) where offset or abbreviation changes, by weekly steps."""
        found = []
        t = start
        here = self.at(t)
        while t < end:
            n = min(t + 7 * 86400, end)
            there = self.at(n)
            if there != here:
                lo, hi = t, n
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if self.at(mid) == here:
                        lo = mid
                    else:
                        hi = mid
                found.append(hi)
                here = self.at(hi)
                # Another change within the step: look again from this one.
                n = hi
            t = n
        return found


class Random:
    """A small, fixed generator (splitmix64), so cases never change by Python version."""

    def __init__(self, seed):
        self.state = seed & (2**64 - 1)

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & (2**64 - 1)
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & (2**64 - 1)
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & (2**64 - 1)
        return z ^ (z >> 31)

    def between(self, lo, hi):
        return lo + self.next() % (hi - lo)


def epoch(year, month=1, day=1):
    return int((datetime(year, month, day, tzinfo=timezone.utc) - EPOCH_UTC).total_seconds())


def far_future(t, year):
    """t moved by whole 400-year cycles to about `year`."""
    return t + (year - 9000) * YEAR // CYCLE * CYCLE


def oracle_cases(oracle, times, rng, abbr_index):
    """A zone's cases: instants with offsets and abbreviations, then wall times."""
    instants = {}
    walls = {}
    lo, hi = epoch(1800), epoch(2100)
    last = times[-1] if times else lo
    changes = list(times)
    changes += oracle.changes(max(last + 1, epoch(1970)), epoch(2041))
    # A year of rules far ahead, and the same moved to about year 100 billion.
    far = oracle.changes(epoch(9000), epoch(9001))
    far_shifted = [far_future(t, 99_999_999_000) for t in far]
    far_shifted += [far_future(t, 1_000_000) for t in far]

    def add_instant(t, near=None):
        instants[t] = oracle.at(t if near is None else near)

    def add_wall(w, near=None):
        if near is None:
            walls[w] = oracle.wall(w)
        else:
            count, eo, lo_ = oracle.wall(near)
            walls[w] = (count, eo, lo_)

    for group, shift in ((changes, None), (far, None), (far_shifted, "far")):
        for t in group:
            near = None
            if shift:
                near = t - (t - epoch(9000)) // CYCLE * CYCLE
                assert epoch(9000) <= near < epoch(9001)
            for d in (-1, 0, 1):
                add_instant(t + d, None if near is None else near + d)
            before = oracle.at((near if near is not None else t) - 1)[0]
            after = oracle.at(near if near is not None else t)[0]
            a, b = sorted((t + before, t + after))
            for w in {a - 1, a, b - 1, b}:
                add_wall(w, None if near is None else w - t + near)
    for _ in range(12):
        add_instant(rng.between(lo, hi))
        add_wall(rng.between(lo, hi))
    # Before the first transition, the zone's first offset, back to the start of the range.
    first = times[0] if times else lo
    min_t = -3_155_695_262_167_219_200 + 2 * 86400
    early = epoch(1, 1, 3)
    if first > early:
        for t in (min_t, rng.between(min_t, early), rng.between(early, first)):
            add_instant(t, early if t < early else None)
        for w in (min_t + 86400, rng.between(min_t, early)):
            add_wall(w, early)
    # Far ahead, by the rule, at instants of year 9000 moved by whole cycles.
    for year in (10_000, 1_000_000, 1_000_000_000, 99_999_999_000):
        near = rng.between(epoch(9000), epoch(9001))
        add_instant(far_future(near, year), near)
    out = []
    varint(len(instants), out)
    prev = 0
    for t in sorted(instants):
        off, abbr = instants[t]
        varint(zigzag(t - prev), out)
        varint(flagged_signed(off), out)
        varint(abbr_index.setdefault(abbr, len(abbr_index)), out)
        prev = t
    varint(len(walls), out)
    prev = 0
    for w in sorted(walls):
        count, eo, lo_ = walls[w]
        varint(zigzag(w - prev), out)
        varint(count, out)
        varint(flagged_signed(eo), out)
        varint(flagged_signed(lo_ - eo), out)
        prev = w
    return "".join(out), len(instants), len(walls)


# Output


def literal(s):
    assert all(c not in s for c in '"\\$'), s
    return f'"{s}"'


def chunks(items, width=92, indent="      "):
    lines, line = [], indent
    for item in items:
        piece = item + ", "
        if len(line) + len(piece) > width and line.strip():
            lines.append(line.rstrip())
            line = indent
        line += piece
    if line.strip():
        lines.append(line.rstrip())
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tz", required=True, help="a checkout of github.com/eggert/tz")
    ap.add_argument("--zic", help="its zic (default: TZ/zic)")
    ap.add_argument("--out", default=os.path.join(ROOT, "src"), help="where to write (default: src)")
    args = ap.parse_args()
    zic = args.zic or os.path.join(args.tz, "zic")
    version = subprocess.run([zic, "--version"], capture_output=True, text=True, check=True).stdout.split()[-1]
    zones, links = names(args.tz)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([zic, "-b", "slim", "-d", tmp] + [os.path.join(args.tz, f) for f in SOURCES], check=True)
        data = {z: tzif(os.path.join(tmp, z)) for z in zones}
        records = {z: zone_record(*data[z]) for z in zones}
        abbrs = sorted({a for kept, _, _ in records.values() for _, a in kept})
        abbr_index = {a: k for k, a in enumerate(abbrs)}
        encoded = {z: encode_zone(records[z], abbr_index) for z in zones}
        distinct = list(dict.fromkeys(encoded[z] for z in sorted(zones)))
        index = {s: k for k, s in enumerate(distinct)}
        ids = sorted(zones + list(links))
        zone_of = []
        for name in ids:
            varint(index[encoded[links.get(name, name)]], zone_of)

        oracle_abbrs = {}
        cases = []
        totals = [0, 0]
        for z in sorted(zones):
            oracle = Oracle(os.path.join(tmp, z), z)
            rng = Random(zlib.crc32(z.encode()))
            text, ni, nw = oracle_cases(oracle, data[z][0], rng, oracle_abbrs)
            cases.append((z, text))
            totals[0] += ni
            totals[1] += nw
        link_cases = []
        probes = [epoch(1900, 1, 1), epoch(2026, 1, 15), epoch(2026, 7, 15)]
        for name in sorted(links):
            oracle = Oracle(os.path.join(tmp, name), name)
            out = []
            for t in probes:
                off, abbr = oracle.at(t)
                varint(flagged_signed(off), out)
                varint(oracle_abbrs.setdefault(abbr, len(oracle_abbrs)), out)
            link_cases.append((name, "".join(out)))

    transitions = sum(len(records[z][1]) for z in zones)
    write_data(args.out, version, abbrs, ids, "".join(zone_of), distinct, len(zones), len(links), transitions)
    write_oracle(args.out, version, oracle_abbrs, cases, link_cases, totals, probes)


def write_data(out, version, abbrs, ids, zone_of, distinct, nzones, nlinks, transitions):
    body = ",\n".join(f"      {literal(s)}" for s in distinct)
    text = f"""# Time zone data

Generated by `scripts/tzdb.py` from release {version} of the tz database
(github.com/eggert/tz, in the public domain; see NOTICE), its default
build: {nzones} zones, {nlinks} links, and {transitions} transitions. Don't edit by
hand; how it's packed is in the script.

    /** The tz database release Solstia's zones come from. */
    export let tzVersion = "{version}";

Abbreviations, every id with the zone it names, and the {len(distinct)} zones'
packed strings.

    let tzAbbreviations = {literal(" ".join(abbrs))};
    let tzIds = {literal(" ".join(ids))};
    let tzZoneOf = {literal(zone_of)};
    let tzZones: List<String> = [
{body},
    ];
"""
    with open(os.path.join(out, "tzdb.temper.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_oracle(out, version, oracle_abbrs, cases, link_cases, totals, probes):
    abbrs = sorted(oracle_abbrs, key=oracle_abbrs.get)
    zone_lines = "\n".join(f"      checkZoneCases({literal(z)}, {literal(t)}, abbreviations, report);" for z, t in cases)
    link_lines = "\n".join(f"      checkLinkCases({literal(n)}, {literal(t)}, abbreviations, report);" for n, t in link_cases)
    probe_list = ", ".join(f"{p}i64" for p in probes)
    text = f"""# Time zone oracle

Generated by `scripts/tzdb.py` from Python's `zoneinfo` reading the
same compiled files of tz {version} as [the data](tzdb.temper.md): don't
edit by hand. Every zone's transitions, and its rules' changes through
2040, at a second before, at, and after; the wall times at the edges of
each gap and overlap; sampled instants and wall times from 1800 to
2100; before the first transition; and far ahead, where the rules
repeat every 400 years: {totals[0]} instants and {totals[1]} wall times in all.

    test("time zones agree with Python's zoneinfo") {{
      let abbreviations = {literal(" ".join(abbrs))}.split(" ");
      let report = new OracleReport();
{zone_lines}
      assert(report.failures == 0) {{ report.text }};
    }}

Each link, at {", ".join(str(p) for p in probes)} seconds.

    test("time zone links agree with Python's zoneinfo") {{
      let abbreviations = {literal(" ".join(abbrs))}.split(" ");
      let report = new OracleReport();
      let probes = [{probe_list}];
{link_lines.replace("abbreviations, report", "abbreviations, probes, report")}
      assert(report.failures == 0) {{ report.text }};
    }}
"""
    with open(os.path.join(out, "tzdb-oracle.temper.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    sys.exit(main())
