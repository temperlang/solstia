# /// script
# requires-python = ">=3.11"
# ///
"""Packs the site's map: time zone bands, coastlines, and zones' cities.

    uv run scripts/mapdata.py --tz path/to/tz [--bands FILE] [--coasts FILE]

Writes `site/data/zones-map.json`, which the site's build copies as it is:

- **Bands:** Natural Earth's time zones (`ne_10m_time_zones`), each
  feature's rings simplified (Douglas-Peucker, to TOLERANCE degrees),
  with its nominal offset in hours and its place names. They're
  standard-time bands as Natural Earth drew them (about 2012), not tz
  zones.
- **Coastlines:** Natural Earth's 1:110m set, as Geodessa's site packs
  them.
- **Cities:** each tz zone's principal location, from the tz release's
  `zone1970.tab`, so the map can name the zones near a click.

Coordinates are rounded to 1/SCALE degrees, each ring's first pair as is
and each next its difference from the one before. Natural Earth's files
come from its repo at a pinned commit (or the files given, which must be
the same bytes). Natural Earth is public domain ("Made with Natural
Earth"), as the tz database is; see NOTICE.
"""

import argparse
import hashlib
import json
import math
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data" / "zones-map.json"

COMMIT = "ca96624a56bd078437bca8184e78163e5039ad19"  # natural-earth-vector, 2022-06-02, as Geodessa pins
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{COMMIT}/geojson"
BANDS = (f"{BASE}/ne_10m_time_zones.geojson", "aa52ab97e5f906693f31fe2e625c9d6be78a4e74fcd4142a7261235b355cacfe")
COASTS = (f"{BASE}/ne_110m_coastline.geojson", "851f581ff5ffb844deed8ae1a9ce22e3c4bb3d74fa342cadb5d8e39b41ae7c3c")
SCALE = 10
TOLERANCE = 0.2


def source(pinned: tuple[str, str], path: str | None) -> dict:
    url, sha256 = pinned
    if path:
        data = Path(path).read_bytes()
    else:
        with urllib.request.urlopen(url) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"Not the pinned file: {url}")
    return json.loads(data)


def simplify(points: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Douglas-Peucker, in degrees as if flat, keeping the ends."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x1, y1), (x2, y2) = points[first], points[last]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        far, at = -1.0, -1
        for k in range(first + 1, last):
            x, y = points[k]
            d = abs(dy * (x - x1) - dx * (y - y1)) / length if length else math.hypot(x - x1, y - y1)
            if d > far:
                far, at = d, k
        if far > tolerance:
            keep[at] = True
            stack += [(first, at), (at, last)]
    return [p for p, k in zip(points, keep) if k]


def pack(points: list[tuple[float, float]]) -> list[int]:
    """Rounded and delta-encoded, without repeats."""
    flat = []
    last = (0, 0)
    for lon, lat in points:
        point = (round(lon * SCALE), round(lat * SCALE))
        if flat and point == last:
            continue
        flat += [point[0] - last[0], point[1] - last[1]]
        last = point
    return flat


def ring(points: list[tuple[float, float]]) -> list[int] | None:
    """A closed ring, simplified, or None if too small to see. Its first
    point is split at the one farthest from it, so both halves keep their
    ends."""
    points = [(p[0], p[1]) for p in points]
    if points[0] == points[-1]:
        points = points[:-1]
    if len(points) < 3:
        return None
    far = max(range(len(points)), key=lambda k: math.hypot(points[k][0] - points[0][0], points[k][1] - points[0][1]))
    half = simplify(points[: far + 1], TOLERANCE) + simplify(points[far:] + [points[0]], TOLERANCE)[1:-1]
    flat = pack(half)
    return flat if len(flat) >= 6 else None


def bands(geojson: dict) -> list[dict]:
    out = []
    for feature in geojson["features"]:
        props = feature["properties"]
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        rings = [r for polygon in polygons for part in polygon if (r := ring(part))]
        if rings:
            out.append({"zone": props["zone"], "places": props["places"] or "", "rings": rings})
    # By offset, then places, so the file's order doesn't depend on Natural Earth's.
    out.sort(key=lambda band: (band["zone"], band["places"], band["rings"]))
    return out


def coasts(geojson: dict) -> list[list[int]]:
    lines = []
    for feature in geojson["features"]:
        geometry = feature["geometry"]
        parts = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
        for part in parts:
            flat = pack([(p[0], p[1]) for p in part])
            if len(flat) >= 4:
                lines.append(flat)
    return lines


def iso6709(text: str) -> tuple[float, float]:
    """zone1970.tab's `±DDMM±DDDMM` or `±DDMMSS±DDDMMSS`, as latitude and longitude."""
    split = max(text.rfind("+"), text.rfind("-"))
    values = []
    for part, degree_digits in ((text[:split], 2), (text[split:], 3)):
        sign = -1 if part[0] == "-" else 1
        digits = part[1:]
        degrees, rest = int(digits[:degree_digits]), digits[degree_digits:]
        minutes = int(rest[:2])
        seconds = int(rest[2:4]) if len(rest) > 2 else 0
        values.append(sign * (degrees + minutes / 60 + seconds / 3600))
    return values[0], values[1]


def cities(tz: Path) -> list[list]:
    out = []
    for line in (tz / "zone1970.tab").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        _, coordinates, id, *_ = line.split("\t")
        lat, lon = iso6709(coordinates)
        out.append([id, round(lat * SCALE), round(lon * SCALE)])
    return sorted(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tz", required=True, help="a checkout of the tz database at the release Solstia bundles")
    parser.add_argument("--bands", help="ne_10m_time_zones.geojson, instead of fetching it")
    parser.add_argument("--coasts", help="ne_110m_coastline.geojson, instead of fetching it")
    options = parser.parse_args()
    tz = Path(options.tz)
    version = (tz / "version").read_text(encoding="utf-8").strip()
    packed = {
        "source": "Made with Natural Earth: ne_10m_time_zones and ne_110m_coastline, public domain; "
        f"cities from the tz database's zone1970.tab, {version}, public domain",
        "scale": SCALE,
        "tolerance": TOLERANCE,
        "bands": bands(source(BANDS, options.bands)),
        "coasts": coasts(source(COASTS, options.coasts)),
        "cities": cities(tz),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(packed, separators=(",", ":"), ensure_ascii=False)
    # A line per band, coastline, and city, for readable diffs.
    text = text.replace('},{"zone"', '},\n{"zone"').replace("],[", "],\n[")
    OUT.write_text(text + "\n", encoding="utf-8")
    points = sum(len(r) for b in packed["bands"] for r in b["rings"]) // 2
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(packed['bands'])} bands, {points} points, {len(packed['cities'])} cities")


if __name__ == "__main__":
    main()
